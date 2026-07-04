%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage4.m -- Capture MATLAB golden I/O for the Stage-4b heuristic
% annotator (the default Tendstr='Energy' path). None of these have a golden in
% func_goldens*.mat. Run with BRAVEHEART "original/" on the path.
% Writes ../reference/func_goldens_stage4.mat (-v7 so scipy.io.loadmat can read it).
% Does NOT touch the existing goldens.
%
% Inputs come from example1.xml (real raw 12-lead ECG). The primary gate is the
% end-to-end autoMFannotate -> annoMF fiducial set on the Kors VM lead, reproducing
% the multi-beat Beats.m call. Per-primitive unit goldens (waveStart2/waveStartPk/
% waveEnd2/waveEndPk/energyoff) are captured for one representative interior beat by
% mirroring annoMF's internal window computation up to each call site. All indices
% are 1-based (the Python port is 0-based; the test bridges with +/-1). 1-D arrays
% are stored as rows.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage4()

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
QRsamp     = ap.QRsamp(hz);       % round(100*hz/1000)
RSsamp     = ap.RSsamp(hz);
STstartsmp = ap.STstartsamp(hz);  % round(100*hz/1000)
MFwidth    = ap.MF_width_samp(hz);% round(40*hz/1000)
thr        = ap.autoMF_thresh;    % 20
autoMF     = ap.autoMF;           % 1

% STendsamp is a per-beat vector built exactly as Beats.m does for length(QRS)~=1
RR = diff(QRS); RR(end+1) = round(mean(RR));
STendsamp = ap.STendsamp(RR);     % round(0.01*STend*RR)

F.anno_qrsamp   = QRsamp;
F.anno_rssamp   = RSsamp;
F.anno_ststart  = STstartsmp;
F.anno_mf_width = MFwidth;
F.anno_thresh   = thr;
F.anno_stendsamp = STendsamp(:)';

% ================= end-to-end autoMFannotate (primary gate) =================
[Q, newQRS, S, T, Tend] = autoMFannotate(VM, QRS, QRsamp, [], RSsamp, ...
    STstartsmp, STendsamp, 'Energy', autoMF, MFwidth, thr, hz, 0);
F.anno_q    = Q(:)';
F.anno_qrs  = newQRS(:)';
F.anno_s    = S(:)';
F.anno_t    = T(:)';
F.anno_tend = Tend(:)';

% ================= per-primitive unit goldens (representative beat) =================
% Mirror autoMFannotate's window setup + annoMF's per-beat prefix, then evaluate each
% wave primitive on one interior beat. This duplicates ~20 lines of the annotator so
% the exact call-site scalar args are captured; outputs come from the real functions.
fsprime = deriv5(VM, 't');
fspp    = deriv2nd5(VM, 't');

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
    e1 = []; e2 = []; e = ee;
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
[~, TT] = max(VM(Tstartw:Tendw)); TT = TT + Tstartw-1;
eoff = energyoff(VM, fsprime, TT, Tendw, R, RRint, 0);

% store the representative-beat scalar args (1-based) + primitive outputs
F.beat_R   = R;
F.beat_startw = startw;
F.beat_endw   = endw;
F.beat_ss  = ss;
F.beat_ee  = ee;
F.beat_minS_le_ee = double(minS <= ee);
F.beat_T   = TT;
F.beat_Tendw = Tendw;
F.beat_RR  = RRint;

F.ws2_pk = R;   F.ws2_startw = startw; F.ws2_endw = ss;  F.ws2_out  = empty2nan(s1);
F.wspk_startw = startw; F.wspk_pk = ss;                  F.wspk_out = empty2nan(s2);
F.we2_pk = R;   F.we2_startw = ee;     F.we2_endw = endw; F.we2_out = empty2nan(e1);
F.wepk_pk = ee; F.wepk_endw = endw;                      F.wepk_out = empty2nan(e2);
F.eoff_T = TT;  F.eoff_endw = Tendw;   F.eoff_R = R;  F.eoff_RR = RRint;
F.eoff_out = empty2nan(eoff);

% ---- save (-v7 for scipy) ----
save(fullfile(refdir, 'func_goldens_stage4.mat'), '-struct', 'F', '-v7');
fprintf('Wrote func_goldens_stage4.mat with %d fields\n', numel(fieldnames(F)));

end

% ---- helpers ----
function v = empty2nan(x)
    if isempty(x); v = NaN; else; v = double(x); end
end
