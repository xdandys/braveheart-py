%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage5.m -- Capture MATLAB golden I/O for the Stage-5 core data
% classes (Annoparams, ECG12, VCG, Beats) by driving the real MATLAB classes
% end-to-end on example1.xml. These class-method outputs have no golden yet.
% Run with BRAVEHEART "original/" on the path (this script cd's into it).
% Writes ../reference/func_goldens_stage5.mat (-v7 so scipy.io.loadmat can read).
% Does NOT touch the existing goldens.
%
% All fiducial/sample indices are 1-based (the Python port stores 0-based; the
% tests bridge with +/-1). 1-D arrays are stored as rows; NxM matrices as-is.
% NaN Tend values are preserved (stored as NaN).
%
% Coverage note: example1 is clean sinus. remove_pacer_spikes is exercised with an
% artificially large pacer_spike_width so every beat is treated as "paced" -- this
% drives the NaN-blank + fillmissing('linear') path even though the ECG is not
% actually paced (the numeric fillmissing parity is what matters).
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage5()

proj   = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
cd(proj);
warning('off','all');
rng(12345);

ap  = Annoparams();
ecg = ECG12(char(fullfile('Example ECGs', 'example1.xml')), 'muse_xml');
hz  = ecg.hz;
maxRR_hr = 60;   % only used by the LF auto-level path (level_lf==0); inert here

F = struct();
F.hz = hz;

% ---- raw leads (canonical ECG12 order I,II,III,avR,avF,avL,V1..V6), 12xN ----
raw = [ecg.I(:)'; ecg.II(:)'; ecg.III(:)'; ecg.avR(:)'; ecg.avF(:)'; ecg.avL(:)'; ...
       ecg.V1(:)'; ecg.V2(:)'; ecg.V3(:)'; ecg.V4(:)'; ecg.V5(:)'; ecg.V6(:)'];
F.raw_leads = raw;
F.units = ecg.units;

% ================= Annoparams sample helpers =================
F.ap_qr      = ap.QRsamp(hz);
F.ap_rs      = ap.RSsamp(hz);
F.ap_ststart = ap.STstartsamp(hz);
F.ap_mfwidth = ap.MF_width_samp(hz);
F.ap_shiftq  = ap.shiftq_samp(hz);   % negative
F.ap_shiftt  = ap.shiftt_samp(hz);
F.ap_covmf   = ap.cov_mf_samp(hz);
F.ap_pacwidth = ap.pacer_spike_width_samp(hz);
F.ap_pacmf   = ap.pacer_mf_samp(hz);

% ================= ECG12.filter =================
[fecg, hplvl] = ecg.filter(maxRR_hr, ap);
F.filt_leads = [fecg.I(:)'; fecg.II(:)'; fecg.III(:)'; fecg.avR(:)'; fecg.avF(:)'; ...
                fecg.avL(:)'; fecg.V1(:)'; fecg.V2(:)'; fecg.V3(:)'; fecg.V4(:)'; ...
                fecg.V5(:)'; fecg.V6(:)'];
F.filt_lvl = hplvl;

% ================= VCG from ECG12 (Kors) =================
vcg = VCG(ecg, ap);
F.vcg_X = vcg.X(:)';
F.vcg_Y = vcg.Y(:)';
F.vcg_Z = vcg.Z(:)';
F.vcg_VM = vcg.VM(:)';

% ---- peaks ----
qrs = vcg.peaks(ap);
F.peaks = qrs(:)';

% ---- baseline_shift (sgolay shift_onelead) ----
vsh = vcg.baseline_shift(ap);
F.bshift_X = vsh.X(:)';
F.bshift_Y = vsh.Y(:)';
F.bshift_Z = vsh.Z(:)';

% ---- inverse transform ecg() (pinv) ----
einv = vcg.ecg('Kors');
F.inv_leads = [einv.I(:)'; einv.II(:)'; einv.V1(:)'; einv.V2(:)'; einv.V3(:)'; ...
               einv.V4(:)'; einv.V5(:)'; einv.V6(:)'];

% ---- stretch_x ----
F.stretch_factor = 1.5;
vst = vcg.stretch_x(F.stretch_factor);
F.stretch_X = vst.X(:)';
F.stretch_Y = vst.Y(:)';
F.stretch_Z = vst.Z(:)';

% ================= Beats: multi-beat heuristic annotation =================
beats = Beats(vcg, qrs, ap);
F.b_q    = beats.Q(:)';
F.b_qrs  = beats.QRS(:)';
F.b_s    = beats.S(:)';
F.b_t    = beats.T(:)';
F.b_tend = beats.Tend(:)';
F.beatmatrix = beats.beatmatrix();

% ---- medianloc ----
[startb, endb, qonb, qoffb, toffb] = beats.medianloc(vcg, ap);
F.ml_startb = startb(:)';
F.ml_endb   = endb(:)';
F.ml_qonb   = qonb(:)';
F.ml_qoffb  = qoffb(:)';
F.ml_toffb  = toffb(:)';

% ---- find_outliers / find_pvcs ----
bo = beats.find_outliers(vcg, ap);
F.outlier = double(bo.outlier(:)');
bp = beats.find_pvcs(vcg, ap);
F.pvc = double(bp.pvc(:)');

% ---- fixTend (force an interior NaN Tend) ----
Tend_mod = beats.Tend;
Tend_mod(3) = NaN;
bt = Beats(beats.Q, beats.QRS, beats.S, beats.T, Tend_mod);
bt2 = bt.fixTend(ap);
F.ft_tend_in  = Tend_mod(:)';
F.ft_tend_out = bt2.Tend(:)';

% ================= ECG12.medianbeat + VCG.medianbeat =================
[mecg, ~] = ecg.medianbeat(startb, endb);
F.mecg_I = mecg.I(:)';
[medvcg, mbeatsig] = vcg.medianbeat(startb, endb);
F.med_X = medvcg.X(:)';
F.med_VM = medvcg.VM(:)';
F.mbeatsig_X = mbeatsig.X;   % NxM

% ---- single-beat NNetV2 median re-annotation ----
medQRS = find(medvcg.VM == max(medvcg.VM), 1);
mbeats = Beats(medvcg, medQRS, ap);
F.nn_q    = double(mbeats.Q(1));
F.nn_s    = double(mbeats.S(1));
F.nn_t    = double(mbeats.T(1));
F.nn_tend = double(mbeats.Tend(1));
F.nn_qrs  = double(mbeats.QRS(1));

% ================= remove_pacer_spikes (fillmissing path) =================
ap2 = ap;
ap2.pacer_spike_width = 500;   % force every beat "paced" to drive the blank+fill
F.pac_width_ms = ap2.pacer_spike_width;
[spikeless, ~] = vcg.remove_pacer_spikes(qrs, ap2);
F.pac_X  = spikeless.X(:)';
F.pac_Y  = spikeless.Y(:)';
F.pac_Z  = spikeless.Z(:)';
F.pac_VM = spikeless.VM(:)';
F.pac_endspikes = spikeless.endspikes(:)';

% ================= write =================
save(fullfile(refdir, 'func_goldens_stage5.mat'), '-struct', 'F', '-v7');
fprintf('wrote func_goldens_stage5.mat (%d fields)\n', numel(fieldnames(F)));

end
