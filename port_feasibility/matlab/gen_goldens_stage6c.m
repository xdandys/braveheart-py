%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage6c.m -- Capture MATLAB golden I/O for Stage-6c (lead
% morphology). Like Stage-6b, the existing pipeline_example*.mat carry the
% flattened lead_morph struct but NOT the median 12-lead ECG signals -- and
% Lead_Morphology reads all 12 named leads (I,II,III,avF,avL,avR,V1..V6). The
% median limb leads (III/avF/avL/avR) are per-lead medians and cannot be
% reconstructed from I+II, so we re-run batch_calc and store all 12 median leads
% alongside the median VCG, fiducials, and lead_morph.
%
% Mirrors gen_goldens.m PART A: batch_calc -> batchout.{median_12L, medianvcg1,
% medianbeat} -> Lead_Morphology(m12, mvcg, mbeat, ap) (note the 4th arg ap,
% which VCG_Morphology did not take). The freshly-computed lead_morph is diffed
% against the stored pipeline_example{i}.lead_morph as a consistency check.
%
% Also captures a direct findpeaks width/prominence unit golden (on the J-point
% shifted lead II and VM median signals) to validate the new prominence/width
% port in signal/peaks.py independently of the end-to-end lead_morph diff.
%
% All fiducial indices are 1-based (the Python port stores 0-based; the test
% bridges with -1). 1-D arrays stored as rows. Writes a 1x4 struct array `data`
% to ../reference/func_goldens_stage6c.mat (-v7 so scipy.io.loadmat can read).
% Does NOT touch the existing goldens.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage6c()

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
  mvcg = batchout.medianvcg1;
  m12  = batchout.median_12L;
  mbeat= batchout.medianbeat;

  % lead morphology directly from the same objects the pipeline used
  lm = Lead_Morphology(m12, mvcg, mbeat, ap);

  d = struct();
  d.file = f;
  d.hz   = mvcg.hz;

  % ---- all 12 median leads (order: I,II,III,avF,avL,avR,V1..V6) ----
  d.median_I   = m12.I(:)';
  d.median_II  = m12.II(:)';
  d.median_III = m12.III(:)';
  d.median_avF = m12.avF(:)';
  d.median_avL = m12.avL(:)';
  d.median_avR = m12.avR(:)';
  d.median_V1  = m12.V1(:)';
  d.median_V2  = m12.V2(:)';
  d.median_V3  = m12.V3(:)';
  d.median_V4  = m12.V4(:)';
  d.median_V5  = m12.V5(:)';
  d.median_V6  = m12.V6(:)';

  % ---- median VCG ----
  d.median_X  = mvcg.X(:)';
  d.median_Y  = mvcg.Y(:)';
  d.median_Z  = mvcg.Z(:)';
  d.median_VM = mvcg.VM(:)';

  % ---- endspikes (empty on unpaced examples) ----
  d.endspikes = nan2(mvcg.endspikes);

  % ---- fiducials (1-based) ----
  d.fid_Q    = nan2(mbeat.Q);
  d.fid_QRS  = nan2(mbeat.QRS);
  d.fid_S    = nan2(mbeat.S);
  d.fid_T    = nan2(mbeat.T);
  d.fid_Tend = nan2(mbeat.Tend);

  % ---- 215-field lead_morph struct ----
  d.lead_morph = obj2struct(lm);

  % ---- direct findpeaks width/prominence unit golden ----
  % J-point (QRS-offset) shifted signals over the whole median beat; find every
  % peak >= 0.01 mV prominence so the port's prominence+width are exercised on a
  % multi-peak signal (the same MinPeakProminence twave_values.m uses).
  spt = mbeat.S;
  s2  = m12.II(:)' - m12.II(spt);
  [fp_pks2, fp_locs2, fp_w2, fp_p2] = findpeaks(s2, 'MinPeakProminence', 0.01);
  d.fp_sig_II  = s2;
  d.fp_pks_II  = fp_pks2(:)';
  d.fp_locs_II = fp_locs2(:)';   % 1-based
  d.fp_w_II    = fp_w2(:)';
  d.fp_p_II    = fp_p2(:)';

  svm = mvcg.VM(:)' - mvcg.VM(spt);
  [fp_pksv, fp_locsv, fp_wv, fp_pv] = findpeaks(svm, 'MinPeakProminence', 0.01);
  d.fp_sig_VM  = svm;
  d.fp_pks_VM  = fp_pksv(:)';
  d.fp_locs_VM = fp_locsv(:)';   % 1-based
  d.fp_w_VM    = fp_wv(:)';
  d.fp_p_VM    = fp_pv(:)';

  % ---- consistency check vs the existing pipeline golden ----
  pf = fullfile(refdir, sprintf('pipeline_%s.mat', strrep(f,'.xml','')));
  if exist(pf, 'file')
    P = load(pf);
    worst = compare_structs(P.lead_morph, d.lead_morph);
    fprintf('  %s : lead_morph max|d| vs pipeline = %.3e\n', f, worst);
  else
    fprintf('  %s : (no pipeline golden to cross-check)\n', f);
  end

  if isempty(data); data = d; else; data(i) = d; end
end

save(fullfile(refdir, 'func_goldens_stage6c.mat'), 'data', '-v7');
fprintf('wrote func_goldens_stage6c.mat (%d examples)\n', numel(data));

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


function worst = compare_structs(a, b)
  worst = 0;
  fn = fieldnames(a);
  for i = 1:numel(fn)
    va = a.(fn{i}); vb = b.(fn{i});
    if isnumeric(va) && isnumeric(vb)
      d = abs(va(:) - vb(:));
      d = d(~isnan(d));
      if ~isempty(d); worst = max(worst, max(d)); end
    elseif (ischar(va) || isstring(va)) && ~strcmp(char(va), char(vb))
      fprintf(2, '    string mismatch %s: %s vs %s\n', fn{i}, char(va), char(vb));
    end
  end
end
