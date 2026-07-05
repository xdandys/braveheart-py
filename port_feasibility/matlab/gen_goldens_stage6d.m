%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage6d.m -- Capture MATLAB golden I/O for Stage-6d (beat stats,
% quality, and reference ranges). None of these outputs exist in the pipeline_*
% goldens, so this is a fresh capture (authored while the MATLAB trial lasts).
%
% Mirrors gen_goldens_stage6b/6c PART A: batch_calc builds the whole rhythm, and
% batch_calc.m:300/341 already construct
%     batchout.beat_stats = Beat_Stats(beats_final, 1000/hz)
%     batchout.quality    = Quality(medianvcg1, ecg_raw, beats_final, medianbeat,
%                                   hr_orig, NQRS_orig, correlation_test, noise, ap, qp)
% We store both result structs AND every input needed to re-run the two
% constructors in Python (the Beats rhythm incl. QRS_rem_* lists, the median VCG,
% the raw 12L ECG, the median-beat fiducials + NNet fields, and the scalars).
%
% Also captures the GUI-only reference ranges (normal_ranges / NormalVals /
% AbnormalVals) into a separate `refdata` struct -- these do not come from
% batch_calc.
%
% All fiducial indices are 1-based (the Python port stores 0-based; the test
% bridges with -1). 1-D arrays stored as rows. Writes a 1x4 struct array `data`
% plus a scalar struct `refdata` to ../reference/func_goldens_stage6d.mat (-v7 so
% scipy.io.loadmat can read). Does NOT touch the existing goldens.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage6d()

proj   = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
cd(proj);
warning('off','all');
rng(12345);

examples = {'example1.xml','example2.xml','example3.xml','example4.xml'};

ap = Annoparams();
qp = Qualparams();

data = struct([]);

for i = 1:numel(examples)
  f = examples{i};
  ecg = ECG12(char(fullfile('Example ECGs', f)), 'muse_xml');
  batchout = batch_calc(ecg, [], [], [], [], [], ap, qp, 0, f, []);

  bf    = batchout.beats_final;
  mbeat = batchout.medianbeat;
  mvcg  = batchout.medianvcg1;
  eraw  = batchout.ecg_raw;

  d = struct();
  d.file = f;
  d.hz   = mvcg.hz;
  d.sample_time = 1000/eraw.hz;

  % ---- beats_final (the full rhythm; 1-based R-peaks/fiducials) ----
  d.bf_Q    = bf.Q(:)';
  d.bf_QRS  = bf.QRS(:)';
  d.bf_S    = bf.S(:)';
  d.bf_T    = bf.T(:)';
  d.bf_Tend = bf.Tend(:)';
  % Removal lists (empty on clean examples; keep empty, do NOT nan-fill).
  d.bf_rem_outlier = bf.QRS_rem_outlier(:)';
  d.bf_rem_pvc     = bf.QRS_rem_pvc(:)';
  d.bf_rem_manual  = bf.QRS_rem_manual(:)';
  d.bf_rem_bad     = bf.QRS_rem_bad(:)';

  % ---- median-beat fiducials (1-based) + NNet fields ----
  d.mb_Q    = nan2(mbeat.Q);
  d.mb_QRS  = nan2(mbeat.QRS);
  d.mb_S    = nan2(mbeat.S);
  d.mb_T    = nan2(mbeat.T);
  d.mb_Tend = nan2(mbeat.Tend);
  d.mb_sum_se    = nan2(mbeat.sum_se);
  d.mb_nnet_flag = nan2(mbeat.nnet_flag);
  d.mb_nnet_nan  = nan2(mbeat.nnet_nan);

  % ---- median VCG ----
  d.median_X  = mvcg.X(:)';
  d.median_Y  = mvcg.Y(:)';
  d.median_Z  = mvcg.Z(:)';
  d.median_VM = mvcg.VM(:)';

  % ---- raw 12L ECG (order I,II,III,avF,avL,avR,V1..V6) for missing_leads ----
  d.raw_I   = eraw.I(:)';
  d.raw_II  = eraw.II(:)';
  d.raw_III = eraw.III(:)';
  d.raw_avF = eraw.avF(:)';
  d.raw_avL = eraw.avL(:)';
  d.raw_avR = eraw.avR(:)';
  d.raw_V1  = eraw.V1(:)';
  d.raw_V2  = eraw.V2(:)';
  d.raw_V3  = eraw.V3(:)';
  d.raw_V4  = eraw.V4(:)';
  d.raw_V5  = eraw.V5(:)';
  d.raw_V6  = eraw.V6(:)';
  d.raw_hz  = eraw.hz;

  % ---- Quality scalar inputs ----
  d.hr_orig  = batchout.hr_orig;
  d.NQRS_orig = batchout.NQRS_orig;
  d.noise    = batchout.noise(:)';           % [hf_noise_min lf_noise_max]
  d.corr_X   = batchout.correlation_test.X;
  d.corr_Y   = batchout.correlation_test.Y;
  d.corr_Z   = batchout.correlation_test.Z;

  % ---- OUTPUTS: Beat_Stats (22 fields) + Quality (18 fields) ----
  d.beat_stats = obj2struct(batchout.beat_stats);
  d.quality    = obj2struct(batchout.quality);

  % ---- reference ranges (example-independent; capture once on example1) ----
  if i == 1
    refdata = struct();

    % Direct normal_ranges(age, male, bmi, hr, white) for two demographic sets.
    nr1 = normal_ranges(45, 1, 28, 72, 1);
    refdata.nr1_args = [45 1 28 72 1];   % age male bmi hr white
    refdata.nr1_low  = nr1.low;
    refdata.nr1_high = nr1.high;
    refdata.nr1_est  = nr1.est;

    nr2 = normal_ranges(60, 0, 32, 80, 0);
    refdata.nr2_args = [60 0 32 80 0];
    refdata.nr2_low  = nr2.low;
    refdata.nr2_high = nr2.high;
    refdata.nr2_est  = nr2.est;

    % NormalVals(Age, Male, White, BMI, HR) -- note the arg order.
    % 5 empty args -> population-mean defaults (nargin==0 returns an EMPTY object).
    refdata.nml_pop    = obj2struct(NormalVals([],[],[],[],[]));
    refdata.nml_custom = obj2struct(NormalVals(45, 1, 1, 28, 72));

    % AbnormalVals(VCG_Calc, NormalVals) on example1's median beat.
    geh = VCG_Calc(mvcg, mbeat, ap);
    nml = NormalVals(45, 1, 1, 28, 72);
    refdata.abnormal = obj2struct(AbnormalVals(geh, nml));
    % The 10 geh fields AbnormalVals reads (so Python can rebuild it standalone).
    ab_fields = {'svg_area_mag','svg_area_az','svg_area_el','sai_vm','sai_qrst',...
                 'svg_x','svg_y','svg_z','qrst_angle_area','qrst_angle_peak'};
    geh10 = struct();
    for k = 1:numel(ab_fields)
        geh10.(ab_fields{k}) = geh.(ab_fields{k});
    end
    refdata.geh10 = geh10;
  end

  if isempty(data); data = d; else; data(i) = d; end
end

save(fullfile(refdir, 'func_goldens_stage6d.mat'), 'data', 'refdata', '-v7');
fprintf('wrote func_goldens_stage6d.mat (%d examples + refdata)\n', numel(data));

end


function v = nan2(x)
  if isempty(x); v = NaN; else; v = double(x); end
end


function s = obj2struct(o)
  s = struct();
  p = properties(o);
  for i = 1:numel(p)
    val = o.(p{i});
    if isnumeric(val) || islogical(val)
      s.(p{i}) = double(val);
    elseif ischar(val) || isstring(val)
      s.(p{i}) = char(val);
    end
  end
end
