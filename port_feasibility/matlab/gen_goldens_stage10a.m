%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage10a.m -- Capture MATLAB golden I/O for the Stage-10a
% Tendstr='Tangent'/'Baseline' heuristic-annotator path (the generalized-Gaussian
% T-end fit: findTGauss -> findT -> waveEnd + waveFitGauss/fminsearch). None of
% these have a golden in func_goldens*.mat. Run with BRAVEHEART "original/" on path.
% Writes ../reference/func_goldens_stage10a.mat (-v7 so scipy.io.loadmat can read).
% Does NOT touch the existing goldens.
%
% Mirrors gen_goldens_stage4.m exactly (same example1 Kors VM, same R peaks and
% Annoparams window params), swapping the default 'Energy' Tend method for
% 'Tangent' and 'Baseline'. The primary gate is the end-to-end autoMFannotate ->
% annoMF fiducial set under each method; per-primitive unit goldens (findT, waveEnd,
% findTGauss) are captured on one representative interior beat by mirroring annoMF's
% internal window computation up to the Tend branch. All indices are 1-based (the
% Python port is 0-based; the test bridges with +/-1). 1-D arrays stored as rows.
%
% Parity note: the Tangent/Baseline fiducials involve MATLAB fminsearch, which the
% Python port matches with scipy.optimize.fmin (Nelder-Mead) -- near-exact but NOT
% bit-identical, so the test tolerates |Delta| <= 1 sample, not 0.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage10a()

proj   = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
cd(proj);
warning('off','all');
rng(12345);

ap  = Annoparams();
ecg = ECG12(char(fullfile('Example ECGs', 'example1.xml')), 'muse_xml');
hz  = ecg.hz;

F = struct();
F.hz = hz;

% ---- Kors VM lead + R peaks (wavelet path) ----
[~,~,~,VM] = ecgtransform(ecg.I(:), ecg.II(:), ecg.V1(:), ecg.V2(:), ecg.V3(:), ecg.V4(:), ecg.V5(:), ecg.V6(:), 'Kors');
VM = VM(:);                       % column, as annoMF expects
N  = numel(VM);
QRS = findpeaksecg(VM, ap.maxBPM, hz, ap.pkthresh, 1);
QRS = QRS(:);

F.VM  = VM(:)';
F.N   = N;
F.qrs = QRS(:)';                  % 1-based R-peak locations

% ---- default heuristic params (from Annoparams) ----
QRsamp     = ap.QRsamp(hz);
RSsamp     = ap.RSsamp(hz);
STstartsmp = ap.STstartsamp(hz);
MFwidth    = ap.MF_width_samp(hz);
thr        = ap.autoMF_thresh;
autoMF     = ap.autoMF;

RR = diff(QRS); RR(end+1) = round(mean(RR));
STendsamp = ap.STendsamp(RR);

F.anno_qrsamp    = QRsamp;
F.anno_rssamp    = RSsamp;
F.anno_ststart   = STstartsmp;
F.anno_mf_width  = MFwidth;
F.anno_thresh    = thr;
F.anno_stendsamp = STendsamp(:)';

% ================= end-to-end autoMFannotate (primary gate) =================
[Q, newQRS, S, T, Tend] = autoMFannotate(VM, QRS, QRsamp, [], RSsamp, ...
    STstartsmp, STendsamp, 'Tangent', autoMF, MFwidth, thr, hz, 0);
F.tan_q    = Q(:)';
F.tan_qrs  = newQRS(:)';
F.tan_s    = S(:)';
F.tan_t    = T(:)';
F.tan_tend = Tend(:)';

[Q, newQRS, S, T, Tend] = autoMFannotate(VM, QRS, QRsamp, [], RSsamp, ...
    STstartsmp, STendsamp, 'Baseline', autoMF, MFwidth, thr, hz, 0);
F.bl_q    = Q(:)';
F.bl_qrs  = newQRS(:)';
F.bl_s    = S(:)';
F.bl_t    = T(:)';
F.bl_tend = Tend(:)';

% ================= per-primitive unit goldens (representative beat) =================
% Mirror autoMFannotate's window setup + annoMF's per-beat prefix (identical to
% gen_goldens_stage4.m) up to the Tstartw/Tendw T-search window, then evaluate the
% Tangent/Baseline primitives (findT, waveEnd, findTGauss) on one interior beat.
fsprime = deriv5(VM, 't');
fspp    = deriv2nd5(VM, 't');
baseline_est = zeros(N,1);

% -- autoMFannotate window setup (autoMF=1, no endspikes) --
[widths, ~, ~, ~, ~, removed_beats] = qrs_width_est(VM, QRS, thr, MFwidth, 0);
QRSc = QRS;      QRSc(removed_beats) = [];
STendc = STendsamp(:); STendc(removed_beats) = [];
widths(widths*1000/hz < 60) = round(60 * hz/1000);
RSs = widths; QRs = widths;
qrs_start = QRSc - QRs;  qrs_start(qrs_start < 1) = 1;
qrs_end   = QRSc + RSs;

% -- annoMF prefix: it re-runs qrs_width_est and re-prunes --
[~, ~, ~, startmed, endmed, removed2] = qrs_width_est(VM, QRSc, thr, MFwidth, 0);
QRSc(removed2) = []; qrs_end(removed2) = []; qrs_start(removed2) = [];
STendc(removed2) = []; startmed(removed2) = []; endmed(removed2) = [];
NQRS = numel(QRSc);
RRint = N / NQRS;

% choose an interior beat
p = round(NQRS/2);
R = QRSc(p); startw = qrs_start(p); endw = qrs_end(p);
ss = startmed(p); ee = endmed(p);
if ss < startw; ss = startw+1; end
if ee > endw;   ee = endw-1;   end

% q-wave wiggle (mirrors annoMF)
QRw = R - startw;
qstart = max([ss-round(QRw/4) startw]);
if ss-qstart >= 3
    [~, qp] = findpeaks(VM(qstart:ss));
    qp = qp + qstart - 1;
    if any(qp); ss = qp(end); end
end

s1 = waveStart2(fsprime, R, startw, ss);
s2 = waveStartPk(VM, fspp, startw, ss);
[~, minS] = min(VM(R:endw)); minS = minS + R-1;
if minS <= ee
    e = ee;
else
    e1 = waveEnd2(fsprime, R, ee, endw);
    e2 = waveEndPk(VM, ee, endw);
    e  = min([e1 e2]);
end
s = max([s1 s2]);
if ~any(s); s = startw; end
if ~any(e); e = endw; end

Tstartw = e + STstartsmp;
Tendw   = e + STendc(p);

% -- Tangent/Baseline primitives on the T-search window --
[ft_T, ft_off] = findT(VM, fsprime, fspp, baseline_est, Tstartw, Tendw, 0);
we_out = waveEnd(fsprime, ft_T, Tendw);
[ftg_tan_T, ftg_tan_off] = findTGauss(VM, fsprime, fspp, baseline_est, Tstartw, Tendw, 'Tangent', 0);
[ftg_bl_T,  ftg_bl_off ] = findTGauss(VM, fsprime, fspp, baseline_est, Tstartw, Tendw, 'Baseline', 0);

% store the representative-beat scalar args (1-based) + primitive outputs
F.beat_R      = R;
F.beat_Tstartw = Tstartw;
F.beat_Tendw   = Tendw;

F.ft_T    = empty2nan(ft_T);
F.ft_off  = empty2nan(ft_off);
F.we_pk   = empty2nan(ft_T);   F.we_endw = Tendw;   F.we_out = empty2nan(we_out);
F.ftg_tan_T   = empty2nan(ftg_tan_T);   F.ftg_tan_off = empty2nan(ftg_tan_off);
F.ftg_bl_T    = empty2nan(ftg_bl_T);    F.ftg_bl_off  = empty2nan(ftg_bl_off);

% ---- save (-v7 for scipy) ----
save(fullfile(refdir, 'func_goldens_stage10a.mat'), '-struct', 'F', '-v7');
fprintf('Wrote func_goldens_stage10a.mat with %d fields\n', numel(fieldnames(F)));

end

% ---- helpers ----
function v = empty2nan(x)
    if isempty(x); v = NaN; else; v = double(x); end
end
