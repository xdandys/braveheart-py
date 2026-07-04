%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage4c.m -- Capture MATLAB golden I/O for the Stage-4c median-beat
% selection + outlier/PVC functions: com_or_rpeak, medianloc, median_fit,
% find_outliers, pvc_stats. None of these have a golden in func_goldens*.mat.
% Run with BRAVEHEART "original/" on the path (this script cd's into it).
% Writes ../reference/func_goldens_stage4c.mat (-v7 so scipy.io.loadmat can read).
% Does NOT touch the existing goldens.
%
% Inputs come from example1.xml (real raw 12-lead ECG), reusing the exact Stage-4b
% setup: Kors VM lead, wavelet R-peaks, and the end-to-end autoMFannotate (Energy)
% multi-beat fiducial stack (Q, newQRS, S, Tend) -- 8 clean sinus beats, no NaNs.
% That stack feeds all five Stage-4c functions. All indices are 1-based (the Python
% port is 0-based; the test bridges with +/-1). 1-D arrays are stored as rows;
% NxM/6xN matrices are stored as-is.
%
% NOTE (branch coverage): example1 is clean sinus, so pvc_stats takes the
% "all normal" majority path -- the bigeminy QRS/QT width-tiebreak branch is NOT
% exercised here (accepted; that branch stays flagged # MATLAB-parity in the port).
% median_fit's NaN early-return and find_outliers' NaN-column path are likewise
% not exercised (no NaN fiducials on this example).
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage4c()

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

% ---- Kors VCG (X, Y, Z, VM) + R peaks (wavelet path) ----
[X, Y, Z, VM] = ecgtransform(ecg.I(:), ecg.II(:), ecg.V1(:), ecg.V2(:), ...
    ecg.V3(:), ecg.V4(:), ecg.V5(:), ecg.V6(:), 'Kors');
X = X(:); Y = Y(:); Z = Z(:); VM = VM(:);
N  = numel(VM);
QRS = findpeaksecg(VM, ap.maxBPM, hz, ap.pkthresh, 1);
QRS = QRS(:);

F.VM = VM(:)';
F.X  = X(:)';
F.Y  = Y(:)';
F.Z  = Z(:)';
F.N  = N;

% ---- default heuristic params (from Annoparams), exactly as Beats.m does ----
QRsamp     = ap.QRsamp(hz);
RSsamp     = ap.RSsamp(hz);
STstartsmp = ap.STstartsamp(hz);
MFwidth    = ap.MF_width_samp(hz);
thr        = ap.autoMF_thresh;
autoMF     = ap.autoMF;

RR = diff(QRS); RR(end+1) = round(mean(RR));
STendsamp = ap.STendsamp(RR);

% ================= multi-beat heuristic stack (same as Stage 4b) =================
[Q, newQRS, S, T, Tend] = autoMFannotate(VM, QRS, QRsamp, [], RSsamp, ...
    STstartsmp, STendsamp, 'Energy', autoMF, MFwidth, thr, hz, 0);
Q = Q(:); newQRS = newQRS(:); S = S(:); T = T(:); Tend = Tend(:);

F.q    = Q(:)';
F.qrs  = newQRS(:)';
F.s    = S(:)';
F.t    = T(:)';
F.tend = Tend(:)';

% ================= com_or_rpeak (CoV default + Rpeak) =================
F.cov_thresh   = ap.cov_thresh;
F.cov_mf_samp  = ap.cov_mf_samp(hz);
F.align_flag   = string(ap.align_flag);          % 'CoV'

ap_cov = ap; ap_cov.align_flag = 'CoV';
R_cov = com_or_rpeak(newQRS, VM, hz, ap_cov);
R_cov = R_cov(:);
F.R_cov = R_cov(:)';

ap_rp = ap; ap_rp.align_flag = 'Rpeak';
R_rp = com_or_rpeak(newQRS, VM, hz, ap_rp);
F.R_rpeak = R_rp(:)';

% ================= medianloc (raw + Beats-shifted window) =================
[ml_startb, ml_endb, ml_qoffb] = medianloc(Q, R_cov, S, Tend);
F.ml_startb = ml_startb(:)';
F.ml_endb   = ml_endb(:)';
F.ml_qoffb  = ml_qoffb(:)';

shiftq = ap.shiftq_samp(hz);
shiftt = ap.shiftt_samp(hz);
F.ml_shiftq = shiftq;
F.ml_shiftt = shiftt;
ml_startb_sh = ml_startb + shiftq;
ml_endb_sh   = ml_endb   + shiftt;
F.ml_startb_sh = ml_startb_sh(:)';
F.ml_endb_sh   = ml_endb_sh(:)';

% ================= median_fit (beat stacks + median-beat fidpts) =================
% Beat stacks via medianbeat over the shifted window (as VCG.medianbeat does)
[medX, mfX] = medianbeat(X,  ml_startb_sh, ml_endb_sh);
[medY, mfY] = medianbeat(Y,  ml_startb_sh, ml_endb_sh);
[medZ, mfZ] = medianbeat(Z,  ml_startb_sh, ml_endb_sh);
[medVM, ~]  = medianbeat(VM, ml_startb_sh, ml_endb_sh);
F.mf_X = mfX;    % N x M stacks (rows = beats)
F.mf_Y = mfY;
F.mf_Z = mfZ;

% Median-beat fiducials via a single-beat autoMFannotate (Energy) on the median VM.
% (The default pipeline re-annotates with NNetV2; for this UNIT golden any valid
%  fidpts suffice since the Python test feeds back these exact captured indices.)
medQRS = findpeaksecg(medVM(:), ap.maxBPM, hz, ap.pkthresh, 1);
medQRS = medQRS(:);
medRR  = numel(medVM);                 % single beat: RR ~ beat length
medSTend = ap.STendsamp(medRR);
[fq, ~, fs, ~, ftend] = autoMFannotate(medVM(:), medQRS, QRsamp, [], RSsamp, ...
    STstartsmp, medSTend, 'Energy', autoMF, MFwidth, thr, hz, 0);
fidpts = struct('Q', fq(1), 'S', fs(1), 'Tend', ftend(1));
F.fid_q    = double(fq(1));
F.fid_s    = double(fs(1));
F.fid_tend = double(ftend(1));

median_matrix = struct('X', mfX, 'Y', mfY, 'Z', mfZ);
corr = median_fit(median_matrix, fidpts);
F.corr_x = corr.X;
F.corr_y = corr.Y;
F.corr_z = corr.Z;

% ================= find_outliers (6xN matrix) =================
cutpt = ap.modz_cutoff;
F.cutpt = cutpt;
beatmat_outlier = [Q newQRS S Tend];
[outlier_matrix, ~] = find_outliers(beatmat_outlier, VM, hz, cutpt);
F.outlier_matrix = outlier_matrix;     % 6 x N

% ================= pvc_stats (per X/Y/Z, using CoV-aligned R) =================
beatmat_pvc = [Q R_cov S Tend];
[delX, ncmX, rmseX, pmX, miX] = pvc_stats(ap.pvcthresh, ap.rmse_pvcthresh, ap.keep_pvc, beatmat_pvc, X);
[~,    ~,    ~,     pmY, ~]   = pvc_stats(ap.pvcthresh, ap.rmse_pvcthresh, ap.keep_pvc, beatmat_pvc, Y);
[~,    ~,    ~,     pmZ, ~]   = pvc_stats(ap.pvcthresh, ap.rmse_pvcthresh, ap.keep_pvc, beatmat_pvc, Z);

F.pvc_corr_thresh = ap.pvcthresh;
F.pvc_rmse_thresh = ap.rmse_pvcthresh;
F.pvc_keep        = ap.keep_pvc;

F.pvc_marker_x = double(pmX(:))';
F.pvc_marker_y = double(pmY(:))';
F.pvc_marker_z = double(pmZ(:))';
F.pvc_ncm_x    = ncmX;                 % N x N raw normalized cross-corr
F.pvc_rmse_x   = rmseX;                % N x N raw normalized RMSE
F.pvc_delete_x = double(delX(:))';     % 1-based delete indices (may be empty)
F.pvc_maxidx_x = double(miX);          % 1-based reference-beat index

% >=2-of-3 lead vote (the Stage-5 Beats.find_pvcs combination, pinned here)
P = double(pmX(:)) + double(pmY(:)) + double(pmZ(:));
P(P < 2) = 0; P(P >= 2) = 1;
F.pvc_vote = P(:)';

% ---- save (-v7 for scipy) ----
save(fullfile(refdir, 'func_goldens_stage4c.mat'), '-struct', 'F', '-v7');
fprintf('Wrote func_goldens_stage4c.mat with %d fields\n', numel(fieldnames(F)));

end
