%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens.m -- Capture ALL MATLAB-locked reference artifacts for the Python port.
% Run from BRAVEHEART "original/" dir with that dir on the path. Writes to ../reference/
% and ../artifacts/. Uses -v7 .mat so scipy.io.loadmat can read every file.
%
% Produces:
%   reference/pipeline_exampleN.mat  : full headless pipeline outputs (median beat + GEH)
%   reference/nn_v2_exampleN.mat     : V2 NN internals (signal_filt, scores, fiducials, SE)
%   reference/nn_v1_example1.mat     : V1 NN internals (fsst features, scores, fiducials)
%   reference/func_goldens.mat       : per-function input->output golden vectors
%   artifacts/MedianAnnoNet_meta.mat : V1 standardizeFun params + class labels (also re-dumped)
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens()

proj   = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
artdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/artifacts';
cd(proj);
if ~exist(refdir,'dir'); mkdir(refdir); end
warning('off','all');
rng(12345);

examples = {'example1.xml','example2.xml','example3.xml','example4.xml'};

flags = struct('vcg_calc_flag',1,'lead_morph_flag',1,'vcg_morph_flag',1);

% -------- Standard params (default Annoparams => median_reanno_method = 'NNetV2') --------
ap = Annoparams();
qp = Qualparams();
fprintf('Default median_reanno_method = %s\n', ap.median_reanno_method);

% ================= PART A: full-pipeline goldens (per example) =================
median_vm_ex1 = [];
raw_vcg_ex1 = [];
for i = 1:numel(examples)
  f = examples{i};
  try
    ecg = ECG12(char(fullfile('Example ECGs', f)), 'muse_xml');
    batchout = batch_calc(ecg, [], [], [], [], [], ap, qp, 0, f, []);
    mvcg = batchout.medianvcg1;
    m12  = batchout.median_12L;
    mbeat= batchout.medianbeat;
    [geh, lead_morph, vcg_morph] = module_output(m12, mvcg, mbeat, ap, flags);

    G = struct();
    G.file = f;
    G.hz   = mvcg.hz;
    G.median_VM = mvcg.VM(:)';
    G.median_X  = mvcg.X(:)';
    G.median_Y  = mvcg.Y(:)';
    G.median_Z  = mvcg.Z(:)';
    G.fid_Q    = nan2(mbeat.Q);
    G.fid_QRS  = nan2(mbeat.QRS);
    G.fid_S    = nan2(mbeat.S);
    G.fid_T    = nan2(mbeat.T);
    G.fid_Tend = nan2(mbeat.Tend);
    G.geh        = obj2struct(geh);
    G.lead_morph = obj2struct(lead_morph);
    G.vcg_morph  = obj2struct(vcg_morph);
    save(fullfile(refdir, sprintf('pipeline_%s.mat', strrep(f,'.xml',''))), '-struct', 'G', '-v7');
    fprintf('  [A] pipeline %s : median VM len=%d hz=%d  Q=%s S=%s T=%s Tend=%s\n', ...
        f, numel(G.median_VM), G.hz, s2(mbeat.Q), s2(mbeat.S), s2(mbeat.T), s2(mbeat.Tend));
    if i == 1; median_vm_ex1 = mvcg; raw_vcg_ex1 = batchout.vcg_raw; end
  catch e
    fprintf(2, '  [A] FAIL %s: %s\n', f, e.message);
  end
end

% ================= PART B: NN internals (V2 default + V1) on example1 =================
if ~isempty(median_vm_ex1)
  mvcg = median_vm_ex1;

  % ---- V2 internals: replicate nnet_median_annotateV2 preprocessing exactly ----
  try
    NN = load('MedianAnnoNetV2.mat');
    signal = mvcg.VM; freq = mvcg.hz;
    if freq ~= 500; signal = resample(signal,500,freq); end
    [bb,aa] = butter(4, 100/(500/2), 'low');
    signal_filt = filtfilt(bb, aa, signal);
    mu = mean(signal_filt); sd = std(signal_filt); if sd < 0.01; sd = 1; end
    signal_filt_norm = (signal_filt - mu) ./ sd;
    [~, scoresC] = classify(NN.MedianAnnoNetV2_net, {signal_filt_norm'}, 'ExecutionEnvironment','cpu');
    scores = scoresC{1};                       % 3 x T
    [Q,S,T,Tend,flag,nan_count,sum_se] = nnet_median_annotateV2(mvcg, 'cpu', 0);
    V2 = struct('signal',signal(:)','signal_filt',signal_filt(:)', ...
        'signal_filt_norm',signal_filt_norm(:)','scores',scores, ...
        'Q',nan2(Q),'S',nan2(S),'T',nan2(T),'Tend',nan2(Tend), ...
        'flag',flag,'nan_count',nan_count,'sum_se',sum_se,'hz',freq);
    save(fullfile(refdir,'nn_v2_example1.mat'), '-struct','V2','-v7');
    fprintf('  [B] V2 example1: T=%d scores=%dx%d Q=%s S=%s Tend=%s sum_se=%.4f\n', ...
        numel(signal), size(scores,1), size(scores,2), s2(Q), s2(S), s2(Tend), sum_se);
  catch e
    fprintf(2,'  [B] V2 FAIL: %s\n', e.message);
  end

  % ---- V1 internals: replicate nnet_median_annotate preprocessing (fsst) ----
  try
    S1 = load('MedianAnnoNet.mat');
    standardizeFun = S1.standardizeFun;
    signal = mvcg.VM; freq = mvcg.hz;
    if freq ~= 500; signal = resample(signal,500,freq); end
    k = kaiser(128);
    [sf,fv,~] = fsst(signal, 500, k);
    fidx = (fv > 0.5) & (fv < 40);
    feat = [real(sf(fidx,:)); imag(sf(fidx,:))];       % (2*nbins) x T
    feat_std = standardizeFun(feat);
    [~, scoresC1] = classify(S1.MedianAnnoNet, {feat_std}, 'MiniBatchSize',24, ...
        'SequenceLength','longest','ExecutionEnvironment','cpu');
    scores1 = scoresC1{1};
    V1 = struct('signal',signal(:)','fsst_feat',feat,'fsst_feat_std',feat_std, ...
        'fsst_f',fv(:)','fsst_fidx',double(fidx(:)'),'scores',scores1,'hz',freq);
    save(fullfile(refdir,'nn_v1_example1.mat'), '-struct','V1','-v7');
    fprintf('  [B] V1 example1: feat=%dx%d scores=%dx%d\n', ...
        size(feat,1),size(feat,2), size(scores1,1),size(scores1,2));
  catch e
    fprintf(2,'  [B] V1 FAIL: %s\n', e.message);
  end
end

% ================= PART C: per-function golden vectors =================
F = struct();
try
  mvcg = median_vm_ex1;
  vm = mvcg.VM(:);            % real median VM (500 Hz, ~284 samples)
  X = mvcg.X(:); Y = mvcg.Y(:); Z = mvcg.Z(:);
  N = numel(vm);
  F.vm = vm'; F.X = X'; F.Y = Y'; F.Z = Z'; F.N = N; F.hz = mvcg.hz;

  % Full-length raw signals (~5000 samples) for wavelet functions that need length
  rvm = raw_vcg_ex1.VM(:); rX = raw_vcg_ex1.X(:);
  F.raw_vm = rvm'; F.raw_X = rX'; F.raw_N = numel(rvm);

  % (1) butter + filtfilt (V2 path, fs=500, 100 Hz LP, order 4)
  [bb,aa] = butter(4, 100/250, 'low');
  F.butter_b = bb; F.butter_a = aa;
  F.filtfilt_in = vm';
  F.filtfilt_out = filtfilt(bb, aa, vm)';

  % (2) resample to 500 from 250 and from 997 (anti-alias FIR)
  F.resample_in = vm';
  F.resample_250to500 = resample(vm, 500, 250)';
  F.resample_997to500 = resample(vm, 500, 997)';

  % (3) interp1 spline (2-arg, implicit 1:N grid, not-a-knot) as in VCG.stretch_x
  interp_t = 1:0.5:N;
  F.interp_t = interp_t;
  F.interp1_spline_X = interp1(X, interp_t, 'spline')';
  F.interp1_spline_VM = interp1(vm, interp_t, 'spline')';

  % (4) quantile / prctile
  F.quantile_100 = quantile(vm, 100)';        % 100 evenly spaced quantiles
  F.prctile_25_75 = prctile(vm, [25 75]);
  F.median_omitnan = median([vm; NaN], 'omitnan');

  % (5) svd of [X Y Z] (PCA stand-in; capture U,S,V for sign study)
  XYZ = [X Y Z];
  [U,Sv,Vv] = svd(XYZ, 'econ');
  F.svd_XYZ = XYZ; F.svd_U = U; F.svd_S = diag(Sv)'; F.svd_V = Vv;

  % (6) wden HF denoise (as ecgfilter.m: modwtsqtwolog, soft, mln, level 10, db4)
  %     Applied to a full-length raw lead (level 10 needs length >= 2^10).
  F.wden_in = rX';
  F.wden_out = wden(rX, 'modwtsqtwolog', 's', 'mln', 10, 'db4')';

  % (7) wander_remove pieces: wavedec + wrcoef('a') on mirror(raw lead), sym4
  wl = 'sym4';
  xm = mirror(rX);
  maxlvl = wmaxlev(length(xm), wl);
  [Awd, Dwd] = wavedec(xm, maxlvl, wl);
  n_lvl = ceil(log2((500/2)/(60/60)));    % example freq_c with hr=60 bpm
  approx = wrcoef('a', Awd, Dwd, wl, n_lvl);
  F.wander_wavelet = wl; F.wander_maxlvl = maxlvl; F.wander_n = n_lvl;
  F.wander_in = xm'; F.wander_approx = approx'; F.wander_out = (xm - approx)';

  % (8) modwt / imodwt band reconstruction (findpeakswavelet, sym4) on raw VM
  wlp = 'sym4';
  vmm = mirror(rvm);
  ml = floor(log2(length(rvm)));
  M = modwt(vmm, ml, wlp);
  F.modwt_in = vmm'; F.modwt_wavelet = wlp; F.modwt_maxlvl = ml;
  F.modwt_M = M;                          % (ml+1) x length(vmm)
  Mr = zeros(size(M)); Mr(2:4,:) = M(2:4,:);  % keep sample bands 2-4
  F.imodwt_band234 = imodwt(Mr, wlp)';

  % (9) full findpeakswavelet R-peak detection (uses modwt+quantile+findpeaks) on raw VM
  [QRSpk, QRSwav, Rsig] = findpeakswavelet(rvm, 150, 500, 95, 'sym4');
  F.findpeakswavelet_QRS = QRSpk;
  F.findpeakswavelet_QRSwav = QRSwav;
  F.findpeakswavelet_R = Rsig(:)';

  % (10) cwt (Morse) on a QRS-centered window of the raw VM
  ci = round(numel(rvm)/2);
  seg = rvm(max(1,ci-256):min(numel(rvm),ci+255));
  [cfs, cf] = cwt(seg, 500);
  F.cwt_in = seg'; F.cwt_coefs_real = real(cfs); F.cwt_coefs_imag = imag(cfs); F.cwt_freqs = cf(:)';

  % (11) deriv5 / deriv2nd5 custom kernels (both 't' taylor and 'p' parabolic modes)
  F.deriv5_in = vm';
  F.deriv5_out_t = deriv5(vm,'t')';
  F.deriv5_out_p = deriv5(vm,'p')';
  F.deriv2nd5_out_t = deriv2nd5(vm,'t')';
  F.deriv2nd5_out_p = deriv2nd5(vm,'p')';

  % (12) findpeaks with options used across the code
  [pk1,loc1] = findpeaks(vm, 'MinPeakDistance', round(500*60/150));
  F.findpeaks_mpd_loc = loc1(:)'; F.findpeaks_mpd_pk = pk1(:)';
  [pk2,loc2] = findpeaks(vm, 'SortStr','descend','NPeaks',3);
  F.findpeaks_sort_loc = loc2(:)'; F.findpeaks_sort_pk = pk2(:)';

  save(fullfile(refdir,'func_goldens.mat'), '-struct','F','-v7');
  fprintf('  [C] func_goldens saved (%d fields)\n', numel(fieldnames(F)));
catch e
  fprintf(2,'  [C] FAIL: %s\n%s\n', e.message, getReport(e));
end

% ================= PART D: refresh network meta (labels + V1 norm) =================
try
  S1 = load('MedianAnnoNet.mat');
  meta = struct();
  meta.v1_meanTrain = S1.meanTrain;
  meta.v1_stdTrain  = S1.stdTrain;
  meta.v1_num_neurons = S1.num_neurons;
  meta.v1_classes = string(S1.MedianAnnoNet.Layers(end).Classes);
  % capture standardizeFun behaviour: apply to identity-ish probe so python can match
  probe = randn(20, 30);
  meta.v1_standardize_probe_in = probe;
  meta.v1_standardize_probe_out = S1.standardizeFun(probe);
  S2 = load('MedianAnnoNetV2.mat');
  meta.v2_classes = string(S2.MedianAnnoNetV2_net.Layers(end).Classes);
  save(fullfile(artdir,'MedianAnnoNet_meta.mat'), '-struct','meta','-v7');
  fprintf('  [D] meta saved. V1 classes=%s  V2 classes=%s\n', ...
      strjoin(meta.v1_classes,','), strjoin(meta.v2_classes,','));
catch e
  fprintf(2,'  [D] FAIL: %s\n', e.message);
end

fprintf('DONE.\n');
end

% ---------- helpers ----------
function v = nan2(x)
  if isempty(x); v = NaN; else; v = double(x); end
end
function str = s2(x)
  if isempty(x) || (isnumeric(x) && all(isnan(x))); str = 'NaN'; else; str = num2str(double(x)); end
end
function s = obj2struct(o)
  s = struct();
  try
    p = properties(o);
    for i = 1:numel(p)
      try
        val = o.(p{i});
        if isnumeric(val) || islogical(val)
          s.(p{i}) = double(val);
        elseif ischar(val) || isstring(val)
          s.(p{i}) = char(val);
        end
      catch; end
    end
  catch; end
end
