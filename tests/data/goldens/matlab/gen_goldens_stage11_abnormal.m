%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage11_abnormal.m -- Capture MATLAB goldens for the Stage-11
% "abnormal corpus" resilience branches that the clean sinus examples never hit:
%
%   (1) Quality  -- all 18 out-of-range flags (both polarities) + NaN-fiducial early-out.
%   (2) pvc_stats -- the bigeminy QRS-width label-REVERSAL sub-branch (pvc_stats.m:223).
%   (3) find_outliers -- the NaN-fiducial column-forcing path (find_outliers.m:127).
%
% Two tiers, mirroring gen_goldens_stage11.m:
%   Tier A (struct G): function-level pins on hand-built inputs -- pvc bigeminy
%     reversal, find_outliers NaN column, and the Quality 13 range flags (flipped
%     by tightening the mutable Qualparams around the REAL example1 median beat,
%     both < lo and > hi) plus the sum_se-empty early-out sub-branch.
%   Tier B (struct array data): end-to-end AnnoResult rows for 2 real 200 Hz EDFs
%     at wavelet_level_highpass=9 -- 134140 (non-early-out nnet_flag=1) and 140700
%     (natural NaN-fiducial early-out, sum_se present) -- built exactly as
%     braveheart_batch.m does, plus the 18 Quality fields and the median-beat flags.
%
% Coverage note: the full 3198-file corpus contains NO file with missing_lead=1 or
% a genuine non-early-out nnet_nan=1, so those two Quality sub-branches have no real
% trigger and are left uncovered by golden (missing_leads itself is already golden-
% tested in Stage 3; the Quality forcing they drive is trivial wiring). See
% tests/data/PROVENANCE.md.
%
% All indices 1-based (port stores 0-based; the tests bridge +/-1). Writes
% ../../tests/data/goldens/func_goldens_stage11_abnormal.mat (-v7 for scipy;
% the consolidated goldens home). Touches no existing goldens.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage11_abnormal()

proj    = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir  = '/media/nas/projekty/biopokusy/utils/braveheart_python/tests/data/goldens';
% Tier-B EDFs are the committed fixtures, so this regenerates from the repo alone.
datadir = '/media/nas/projekty/biopokusy/utils/braveheart_python/tests/data/ecg/edf';
cd(proj);
warning('off','all');
rng(12345);

G = struct();

% ================= (A1) pvc_stats bigeminy QRS-width reversal =================
% Two morphology clusters of 2 beats each. Beats 1,3 = WIDE (+gaussian, sigma 12),
% beats 2,4 = NARROW (-gaussian, sigma 4). The correlation window is symmetric
% only on shape, so wide-vs-narrow correlate < 0.95 -> block-diagonal agreement,
% all sum_combined tie -> max_index = 1 (a WIDE beat). QRS-width tiebreak comes
% from the beatmatrix (S-Q), independent of the window: wide QRS=80, narrow QRS=30.
% => reversal fires (narrow "PVC" cluster is >10% narrower) -> pvc_marker=[1 0 1 0].
Rpk   = [150 350 550 750];
wideR = [150 550];
narrR = [350 750];
Ln    = 1000;
t     = 1:Ln;
lead  = zeros(1, Ln);
for R = wideR
    lead = lead + 1.0 * exp(-((t - R).^2) / (2 * 12^2));    % broad positive bump
end
for R = narrR
    lead = lead - 1.0 * exp(-((t - R).^2) / (2 * 4^2));     % sharp negative spike
end
% beatmatrix rows [Q R S Tend], 1-based. Wide: Q=R-40,S=R+40 (QRS=80); Narrow:
% Q=R-15,S=R+15 (QRS=30). Tend=S+60 for all (keeps QT test from also firing).
bm = zeros(4, 4);
for k = 1:4
    R = Rpk(k);
    if ismember(R, wideR); half = 40; else; half = 15; end
    bm(k, :) = [R-half, R, R+half, R+half+60];
end
G.pvc_lead        = row(lead);
G.pvc_beatmatrix  = bm;                 % 4x4, 1-based [Q R S Tend]
G.pvc_corr_thresh = 0.95;
G.pvc_rmse_thresh = 0.1;
G.pvc_keep        = 0;
[di, ncm, rmm, pm, mi] = pvc_stats(G.pvc_corr_thresh, G.pvc_rmse_thresh, ...
    G.pvc_keep, G.pvc_beatmatrix, G.pvc_lead);
G.pvc_delete_index = row(di);
G.pvc_ncm          = ncm;
G.pvc_rmse         = rmm;
G.pvc_pvc_marker   = row(pm);
G.pvc_max_index    = mi;
fprintf('pvc bigeminy: pvc_marker=[%s]  max_index=%d  (expect [1 0 1 0], mi=1)\n', ...
    num2str(G.pvc_pvc_marker), mi);

% ================= (A2) find_outliers NaN-fiducial column =================
% N=4 beats; 3 valid + 1 with Tend=NaN -> that beat's whole column forced to 1.
% Second variant: Q=NaN. Lead is a non-constant sine so the (unused-for-branch)
% area integral is well defined for valid beats.
fo_lead = sin((1:800) / 20) + 0.2 * (1:800) / 800;
fo_beats = [100 110 120 180;
            300 312 322 384;
            500 508 518 580;
            700 710 720 NaN];          % beat 4: Tend = NaN
G.fo_lead    = row(fo_lead);
G.fo_beats   = fo_beats;               % 4x4, 1-based [Q QRS S Tend]
G.fo_hz      = 200;
G.fo_cutpt   = 4;
[om, ~] = find_outliers(G.fo_beats, G.fo_lead, G.fo_hz, G.fo_cutpt);
G.fo_outlier_matrix = om;              % 6x4

fo_beats_q = fo_beats;
fo_beats_q(4, :) = [NaN 710 720 780];  % beat 4: Q = NaN
G.fo_beats_qnan = fo_beats_q;
[omq, ~] = find_outliers(G.fo_beats_qnan, G.fo_lead, G.fo_hz, G.fo_cutpt);
G.fo_outlier_matrix_qnan = omq;
fprintf('find_outliers NaN col: sum(col4)=%d (expect 6)\n', sum(om(:, 4)));

% ================= (A3) Quality 13 range flags + early-out (synthetic) =======
% Baseline = the REAL example1 rhythm (exactly as gen_goldens_stage6d builds it);
% only Qualparams varies. Tightening every metric's [lo,hi] to a finite-huge band
% forces each of the 13 range flags to 1 -- once via the val<lo side, once via
% val>hi. Use finite huge (not Inf) so the intended comparison actually fires.
ap = Annoparams();
qp_def = Qualparams();
ecg1 = ECG12(char(fullfile('Example ECGs', 'example1.xml')), 'muse_xml');
bo1  = batch_calc(ecg1, [], [], [], [], [], ap, qp_def, 0, 'example1.xml', []);

range_names = {'qrs','qt','tpqt','t_mag','hr','num_beats','pct_beats_removed', ...
               'corr','baseline','hf_noise','lf_noise','prob','nnet_se'};
G.q_range_names = range_names;
G.q_example     = 'example1.xml';

% -- low band: [1e12, 1e12+1] -> every (small) real value < lo -> flag via <lo
qp_low = Qualparams();
low_mat = zeros(numel(range_names), 2);
for k = 1:numel(range_names)
    qp_low.(range_names{k}) = [1e12, 1e12+1];
    low_mat(k, :) = [1e12, 1e12+1];
end
q_low = Quality(bo1.medianvcg1, bo1.ecg_raw, bo1.beats_final, bo1.medianbeat, ...
    bo1.hr_orig, bo1.NQRS_orig, bo1.correlation_test, bo1.noise, ap, qp_low);
G.q_range_low_qps = low_mat;
G.q_range_low     = obj2struct(q_low);

% -- high band: [-1e12-1, -1e12] -> every real value > hi -> flag via >hi
qp_high = Qualparams();
high_mat = zeros(numel(range_names), 2);
for k = 1:numel(range_names)
    qp_high.(range_names{k}) = [-1e12-1, -1e12];
    high_mat(k, :) = [-1e12-1, -1e12];
end
q_high = Quality(bo1.medianvcg1, bo1.ecg_raw, bo1.beats_final, bo1.medianbeat, ...
    bo1.hr_orig, bo1.NQRS_orig, bo1.correlation_test, bo1.noise, ap, qp_high);
G.q_range_high_qps = high_mat;
G.q_range_high     = obj2struct(q_high);

fprintf('Quality range flags: low sum13=%d high sum13=%d (expect 13 13)\n', ...
    sum_range_flags(G.q_range_low, range_names), ...
    sum_range_flags(G.q_range_high, range_names));

% -- early-out sub-branch B: synthetic median beat with Tend=NaN, sum_se empty.
%    Beats(Q,QRS,S,T,Tend) 5-arg form leaves nnet_flag/nnet_nan/sum_se empty.
mb_nan = Beats(100, 110, 120, 180, NaN);
q_eo = Quality(bo1.medianvcg1, bo1.ecg_raw, bo1.beats_final, mb_nan, ...
    bo1.hr_orig, bo1.NQRS_orig, bo1.correlation_test, bo1.noise, ap, qp_def);
G.q_earlyout_B = obj2struct(q_eo);
fprintf('Quality early-out B: nnet_flag=%d nnet_nan=%d prob=%d nnet_se=%d sum_se_empty=%d\n', ...
    q_eo.nnet_flag, q_eo.nnet_nan, q_eo.prob, q_eo.nnet_se, isempty(q_eo.sum_se));

% ======================= (B) end-to-end real EDFs =======================
files  = {'converted_20250831_134140.edf', ...   % non-early-out nnet_flag=1
          'converted_20250831_140700.edf'};       % natural NaN-fiducial early-out
format = 'edf';

apB = Annoparams();
apB.wavelet_level_highpass = 9;
qpB = Qualparams();
flags = struct('vcg_calc_flag', 1, 'lead_morph_flag', 1, 'vcg_morph_flag', 1);

header = {};
data   = repmat(empty_record(), 1, numel(files));

for i = 1:numel(files)
  f = files{i};
  [~, basename, fext] = fileparts(f);
  d = empty_record();
  d.file = f;
  try
    ecg = ECG12(char(fullfile(datadir, f)), format);
    d.freq = double(ecg.hz);
    batchout = batch_calc(ecg, [], [], [], [], [], apB, qpB, 0, char(basename), []);

    [geh, lead_morph, vcg_morph] = module_output(batchout.median_12L, ...
        batchout.medianvcg1, batchout.medianbeat, apB, flags);

    ar = AnnoResult(strcat(basename, fext), 'batch', format, apB, ecg, ...
        batchout.hr_orig, batchout.NQRS_orig, batchout.beats_final, ...
        batchout.beat_stats, batchout.correlation_test, batchout.noise, ...
        batchout.quality.prob_value, batchout.quality.sum_se, ...
        batchout.quality.missing_lead, batchout.lead_ispaced, ...
        geh, lead_morph, vcg_morph);

    result = AnnoResult({ar});
    [h, a] = result.export_data();
    if isempty(header); header = h; end

    C  = numel(a);
    rn = nan(1, C);
    for c = 1:C
      v = a{c};
      if isnumeric(v) && isscalar(v)
        rn(c) = double(v);
      elseif ischar(v) || isstring(v)
        rn(c) = str2double(v);
      end
    end
    d.row_num = rn;
    d.qrs_loop_normal = parse_vec(a, h, 'qrs_loop_normal');
    d.t_loop_normal   = parse_vec(a, h, 't_loop_normal');

    bf = batchout.beats_final;
    d.Q = row(bf.Q); d.QRS = row(bf.QRS); d.S = row(bf.S);
    d.T = row(bf.T); d.Tend = row(bf.Tend);

    d.geh_isnan        = double(isnan(geh.svg_x));
    d.lead_morph_isnan = double(isnan(lead_morph.L1_r_wave));
    d.vcg_morph_isnan  = double(isnan(vcg_morph.TCRT));

    d.quality      = obj2struct(batchout.quality);
    d.mb_isnan     = double(any(isnan(batchout.medianbeat.beatmatrix())));
    d.mb_nnet_flag = nan2(batchout.medianbeat.nnet_flag);
    d.mb_nnet_nan  = nan2(batchout.medianbeat.nnet_nan);
    d.missing_lead = nan2(batchout.quality.missing_lead);
    d.ok = 1;
  catch ME
    d.err = ME.message;
    d.ok  = 0;
  end
  data(i) = d;
  fprintf('  %-32s ok=%d nbeats=%d mb_isnan=%s nnet_flag=%s\n', f, d.ok, ...
      numel(d.QRS), num2str(d.mb_isnan), num2str(d.mb_nnet_flag));
end

save(fullfile(refdir, 'func_goldens_stage11_abnormal.mat'), 'G', 'data', 'header', '-v7');
fprintf('wrote func_goldens_stage11_abnormal.mat (%d files, %d header cols, %d ok)\n', ...
    numel(data), numel(header), sum([data.ok]));

end


% ----------------------------------------------------------------------------------
function r = row(x)
  r = double(x(:)');
end

function v = nan2(x)
  if isempty(x); v = NaN; else; v = double(x); end
end

function s = sum_range_flags(qstruct, names)
  s = 0;
  for k = 1:numel(names)
    s = s + double(qstruct.(names{k}));
  end
end

function d = empty_record()
  d = struct('file', '', 'freq', NaN, 'row_num', [], ...
      'qrs_loop_normal', [NaN NaN NaN], 't_loop_normal', [NaN NaN NaN], ...
      'Q', [], 'QRS', [], 'S', [], 'T', [], 'Tend', [], ...
      'geh_isnan', NaN, 'lead_morph_isnan', NaN, 'vcg_morph_isnan', NaN, ...
      'quality', struct(), 'mb_isnan', NaN, 'mb_nnet_flag', NaN, ...
      'mb_nnet_nan', NaN, 'missing_lead', NaN, 'err', '', 'ok', 0);
end

function v = parse_vec(a, h, name)
  idx = find(strcmp(h, name), 1);
  v = [NaN NaN NaN];
  if isempty(idx); return; end
  s = a{idx};
  if isnumeric(s)
    w = double(s(:)');
  else
    w = sscanf(char(s), '%f')';
  end
  n = min(numel(w), 3);
  v(1:n) = w(1:n);
end

function s = obj2struct(o)
  s = struct();
  p = properties(o);
  for i = 1:numel(p)
    val = o.(p{i});
    if isempty(val)
      s.(p{i}) = NaN;          % empty (e.g. sum_se=[]) -> NaN for scipy round-trip
    elseif isnumeric(val) || islogical(val)
      s.(p{i}) = double(val);
    elseif ischar(val) || isstring(val)
      s.(p{i}) = char(val);
    end
  end
end
