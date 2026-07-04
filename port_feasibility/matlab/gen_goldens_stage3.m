%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage3.m -- Capture MATLAB golden I/O for the Stage-3 signal-processing
% layer (filtering, R-peaks, QRS width, pacing-spike removal, noise). None of these
% have a golden in func_goldens*.mat. Run with BRAVEHEART "original/" on the path.
% Writes ../reference/func_goldens_stage3.mat (-v7 so scipy.io.loadmat can read it).
% Does NOT touch the existing goldens.
%
% Inputs come from example1.xml (real raw 12-lead ECG). Where a code path needs a
% paced signal (which example1 is not), a deterministic synthetic spike train is
% injected so the spike branch is exercised. All array goldens are stored as rows;
% 12-lead bundles are stored as 12xN matrices in a documented lead order.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage3()

proj   = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
cd(proj);
warning('off','all');
rng(12345);

ap = Annoparams();
ecg = ECG12(char(fullfile('Example ECGs', 'example1.xml')), 'muse_xml');
hz = ecg.hz;

F = struct();
F.hz = hz;

% ---- raw leads as rows (canonical ECG12 constructor order I,II,III,avR,avF,avL,V1..V6)
I=ecg.I(:)'; II=ecg.II(:)'; III=ecg.III(:)';
avR=ecg.avR(:)'; avF=ecg.avF(:)'; avL=ecg.avL(:)';
V1=ecg.V1(:)'; V2=ecg.V2(:)'; V3=ecg.V3(:)';
V4=ecg.V4(:)'; V5=ecg.V5(:)'; V6=ecg.V6(:)';
raw = [I;II;III;avR;avF;avL;V1;V2;V3;V4;V5;V6];   % 12xN, order I,II,III,avR,avF,avL,V1..V6
F.raw_leads = raw;
N = size(raw, 2);
F.N = N;

% VM lead (Kors) + R peaks used by several functions
[~,~,~,VM] = ecgtransform(I', II', V1', V2', V3', V4', V5', V6', 'Kors');
VM = VM(:)';
F.VM = VM;

% ================= ecgfilter =================
% aps->ecgfilter mapping (from ECG12.filter): lowpass flag drives the HF wden block
% (wavelet_filt / level_lowpass / name_lowpass), highpass flag drives the LF
% wander_remove block (wavelet_filt_lf / level_highpass / name_highpass).
wl   = ap.wavelet_level_lowpass;  wn   = ap.wavelet_name_lowpass;   % HF wden: 1, sym4
wllf = ap.wavelet_level_highpass; wnlf = ap.wavelet_name_highpass;  % LF wander: 10, db4
maxRR = 60;   % maxRR_hr; only used if wavelet_level_highpass==0 (not here)

F.ecgfilter_wl = wl; F.ecgfilter_wn = string(wn);
F.ecgfilter_wllf = wllf; F.ecgfilter_wnlf = string(wnlf);

% both filters on
[a1,a2,a3,a4,a5,a6,a7,a8,a9,a10,a11,a12, lvl_both] = ...
    ecgfilter(I,II,III,avR,avF,avL,V1,V2,V3,V4,V5,V6, hz, maxRR, 1, wl, wn, 1, wllf, wnlf);
F.ecgfilter_both = [a1;a2;a3;a4;a5;a6;a7;a8;a9;a10;a11;a12];
F.ecgfilter_both_lvl = lvl_both;

% HF-only (wden)
[b1,b2,b3,b4,b5,b6,b7,b8,b9,b10,b11,b12, lvl_hf] = ...
    ecgfilter(I,II,III,avR,avF,avL,V1,V2,V3,V4,V5,V6, hz, maxRR, 1, wl, wn, 0, wllf, wnlf);
F.ecgfilter_hf = [b1;b2;b3;b4;b5;b6;b7;b8;b9;b10;b11;b12];
F.ecgfilter_hf_lvl = string(lvl_hf);   % 'N/A'

% LF-only (wander_remove)
[c1,c2,c3,c4,c5,c6,c7,c8,c9,c10,c11,c12, lvl_lf] = ...
    ecgfilter(I,II,III,avR,avF,avL,V1,V2,V3,V4,V5,V6, hz, maxRR, 0, wl, wn, 1, wllf, wnlf);
F.ecgfilter_lf = [c1;c2;c3;c4;c5;c6;c7;c8;c9;c10;c11;c12];
F.ecgfilter_lf_lvl = lvl_lf;

% wander_remove auto-level branch (n=0), used by noise_test LF path
[wr_out, wr_approx, wr_lvl] = wander_remove(hz, 30, mirror(I), wnlf, 0);
F.wander_auto_in = I; F.wander_auto_wavelet = string(wnlf); F.wander_auto_hr = 30;
F.wander_auto_out = wr_out; F.wander_auto_approx = wr_approx; F.wander_auto_lvl = wr_lvl;

% ================= findpeaksecg =================
QRS_wav = findpeaksecg(VM, ap.maxBPM, hz, ap.pkthresh, 1);   % wavelet path
QRS_q   = findpeaksecg(VM, ap.maxBPM, hz, ap.pkthresh, 0);   % quantile/findpeaks path
F.findpeaksecg_maxbpm = ap.maxBPM; F.findpeaksecg_pkthresh = ap.pkthresh;
F.findpeaksecg_wav = QRS_wav(:)';
F.findpeaksecg_quant = QRS_q(:)';

% ================= qrs_width_est =================
qwe_thresh = 50; qwe_mf = 5;
[qw, qqr, qrs_w, sq, eq, rem] = qrs_width_est(VM, QRS_wav, qwe_thresh, qwe_mf, 0);
F.qwe_rpeaks = QRS_wav(:)'; F.qwe_thresh = qwe_thresh; F.qwe_mf = qwe_mf;
F.qwe_width = qw(:)'; F.qwe_qrwidth = qqr(:)'; F.qwe_rswidth = qrs_w(:)';
F.qwe_start = sq(:)'; F.qwe_end = eq(:)'; F.qwe_removed = double(rem(:)');

% ================= baseline_shift_hfs =================
[d1,d2,d3,d4,d5,d6,d7,d8,d9,d10,d11,d12, s1,s2,s3,s4,s5,s6,s7,s8,s9,s10,s11,s12] = ...
    baseline_shift_hfs(I,II,III,avR,avF,avL,V1,V2,V3,V4,V5,V6, hz, QRS_wav);
% stacking order per baseline_shift_hfs: L1,L2,L3,avR,avF,avL,V1..V6
F.bshift_qrs = QRS_wav(:)';
F.bshift_leads = [d1;d2;d3;d4;d5;d6;d7;d8;d9;d10;d11;d12];
F.bshift_shifts = [s1 s2 s3 s4 s5 s6 s7 s8 s9 s10 s11 s12];

% ================= baseline_voltage =================
% duck-typed structs standing in for the VCG / medianbeat objects
mv.VM = VM; mv.hz = hz;
tend = N - 40;
mb.Tend = tend;
F.bv_vm = VM; F.bv_tend = tend;
F.bv_baseline = baseline_voltage(mv, mb);

% ================= mod_z_score / MAD / meanAD =================
z_in = VM(1:600);
F.modz_in = z_in;
F.modz_out = mod_z_score(z_in, hz);
F.mad_in = z_in; F.mad_out = median_abs_dev(z_in);
F.meanad_out = mean_abs_dev(z_in);
% MAD==0 fallback branch (constant vector -> median AD 0 -> uses mean AD)
zc = [ones(1,10) 5];   % 10 equal + 1 outlier => median AD = 0
F.modz_madzero_in = zc;
F.modz_madzero_out = mod_z_score(zc, hz);

% ================= interpolate_pacer_spikes =================
seg = I(1:200);
ix1 = 50; ix2 = 90;
F.interp_seg = seg; F.interp_x1 = ix1; F.interp_x2 = ix2;
F.interp_out = interpolate_pacer_spikes(seg, ix1, ix2, 2);

% ================= wavelet_find_spikes =================
% synthetic mod-Z trace with two clear peaks above pacer_zcut (65)
tt = 1:400;
zsig = 5 + 80*exp(-((tt-120).^2)/8) + 70*exp(-((tt-300).^2)/8);
[wf_locs, ~] = wavelet_find_spikes(zsig, ap);
F.wfs_z = zsig; F.wfs_zcut = ap.pacer_zcut; F.wfs_locs = wf_locs(:)';

% ================= pacer_spike_removal =================
% synthetic signal with narrow spikes at known R peaks (exercises paced branch)
sp_sig = 0.05*sin(2*pi*(1:1000)/250);
sp_locs = [100 300 500 700 900];
for k = sp_locs
    sp_sig(k) = 4; sp_sig(k+1) = -1;   % 2-sample narrow spike
end
psr_thresh = ap.pacer_thresh;
psr_width  = ap.pacer_spike_width_samp(hz);
psr_mf     = ap.pacer_mf_samp(hz);
[el, srs] = pacer_spike_removal(sp_sig, sp_locs, psr_thresh, psr_width, psr_mf);
F.psr_sig = sp_sig; F.psr_qrs = sp_locs;
F.psr_thresh = psr_thresh; F.psr_width = psr_width; F.psr_mf = psr_mf;
F.psr_endspikes = el(:)'; F.psr_signal = srs;

% ================= find_and_interpolate_pacing_spikes_12L =================
% fieldnames order after dropping hz+units: I,II,III,avF,avL,avR,V1..V6
F.pace12_fnorder = "I,II,III,avF,avL,avR,V1,V2,V3,V4,V5,V6";
F.pace12_zcut = ap.pacer_zcut; F.pace12_zpk = ap.pacer_zpk; F.pace12_maxscale = ap.pacer_maxscale;

% Case A: real (unpaced) example1 -> spikeless_ecg is [] (identity), flags all 0
[sl_a, ~, isp_a] = find_and_interpolate_pacing_spikes_12L(ecg, ap, 0);
F.pace12A_in  = fn_stack(ecg);
F.pace12A_paced = double(~isempty(sl_a));
if ~isempty(sl_a); F.pace12A_out = fn_stack(sl_a); end
F.pace12A_flags = fn_flags(isp_a);

% Case B: synthetic paced copy (inject sharp spikes into every lead)
spk_at = [400 1200 2000 2800];
mk = @(x) inject_spikes(x, spk_at);
ecgB = ECG12(hz, ecg.units, mk(I), mk(II), mk(III), mk(avR), mk(avF), mk(avL), ...
    mk(V1), mk(V2), mk(V3), mk(V4), mk(V5), mk(V6));
[sl_b, ~, isp_b] = find_and_interpolate_pacing_spikes_12L(ecgB, ap, 0);
F.pace12B_in  = fn_stack(ecgB);
F.pace12B_paced = double(~isempty(sl_b));
if ~isempty(sl_b); F.pace12B_out = fn_stack(sl_b); end
F.pace12B_flags = fn_flags(isp_b);

% ================= snr =================
sn_noise = I - wden(I,'modwtsqtwolog','s','mln',1,'sym4');
F.snr_sig = I; F.snr_noise = sn_noise; F.snr_val = snr(I, sn_noise);

% ================= noise_test =================
hf_thresh = 25; lf_thresh = 0.05;
[snr_arr, hff, hfm, hfmin, lfv, lff, lfm, lfmax] = noise_test(ecg, hf_thresh, lf_thresh, ap);
F.noise_hf_thresh = hf_thresh; F.noise_lf_thresh = lf_thresh;
F.noise_snr = snr_arr;                 % order I,II,III,avR,avL,avF,V1..V6
F.noise_hf_flag = hff; F.noise_hf_matrix = hfm; F.noise_hf_min = hfmin;
F.noise_lf_var = lfv; F.noise_lf_flag = lff; F.noise_lf_matrix = lfm; F.noise_lf_max = lfmax;

% ================= findHighpassLvl =================
F.fhpl_500_40 = findHighpassLvl(40, 500);
F.fhpl_1000_40 = findHighpassLvl(40, 1000);
F.fhpl_500_2 = findHighpassLvl(2, 500);

% ================= missing_leads =================
[ml0, wl0] = missing_leads(ecg, ap.maxBPM, ap.pkthresh);
F.missing_none_flag = ml0; F.missing_none_which = wl0(:)';
% zero out V3 (position 9 in fieldnames order I,II,III,avF,avL,avR,V1,V2,V3,...)
ecgZ = ECG12(hz, ecg.units, I, II, III, avR, avF, avL, V1, V2, zeros(1,N), V4, V5, V6);
[ml1, wl1] = missing_leads(ecgZ, ap.maxBPM, ap.pkthresh);
F.missing_one_flag = ml1; F.missing_one_which = wl1(:)';

% ---- save (-v7 for scipy) ----
save(fullfile(refdir, 'func_goldens_stage3.mat'), '-struct', 'F', '-v7');
fprintf('Wrote func_goldens_stage3.mat with %d fields\n', numel(fieldnames(F)));

end

% ---- helpers ----
function M = fn_stack(ecgobj)
% stack the 12 leads in ECG12 fieldnames order (I,II,III,avF,avL,avR,V1..V6) as 12xN
    fn = fieldnames(ecgobj); fn(1:2) = [];
    M = zeros(12, length(ecgobj.(fn{1})));
    for k = 1:12
        M(k, :) = ecgobj.(fn{k})(:)';
    end
end

function v = fn_flags(isp)
% 12-vector of paced flags in fieldnames order
    fn = fieldnames(isp);
    v = zeros(1, numel(fn));
    for k = 1:numel(fn)
        v(k) = isp.(fn{k});
    end
end

function y = inject_spikes(x, locs)
    y = x;
    for k = locs
        if k+1 <= numel(y)
            y(k) = y(k) + 3; y(k+1) = y(k+1) - 1.5;
        end
    end
end
