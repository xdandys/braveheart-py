%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage6b.m -- Capture MATLAB golden I/O for Stage-6b (VCG-loop
% morphology). The existing pipeline_example*.mat carry the 42-field vcg_morph
% struct but NOT the median 8-lead ECG (only the median VCG X/Y/Z/VM). tcrt and
% svd_twave both SVD the median 8-lead ECG (leads I,II,V1..V6), which cannot be
% reconstructed from a 3-component VCG -- so 6b needs this dedicated capture of
% the median 8 leads alongside the median VCG, fiducials, and vcg_morph.
%
% Mirrors gen_goldens.m PART A exactly: batch_calc -> batchout.{median_12L,
% medianvcg1, medianbeat} -> VCG_Morphology(m12, mvcg, mbeat). As a consistency
% check, the freshly-computed vcg_morph is diffed against the stored
% pipeline_example{i}.vcg_morph (must match to machine precision).
%
% All fiducial indices are 1-based (the Python port stores 0-based; the test
% bridges with -1). 1-D arrays stored as rows. Writes a 1x4 struct array `data`
% to ../reference/func_goldens_stage6b.mat (-v7 so scipy.io.loadmat can read).
% Does NOT touch the existing goldens.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage6b()

proj   = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
cd(proj);
warning('off','all');
rng(12345);

examples = {'example1.xml','example2.xml','example3.xml','example4.xml'};
flags = struct('vcg_calc_flag',1,'lead_morph_flag',1,'vcg_morph_flag',1);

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

  % VCG-loop morphology directly from the same objects the pipeline used
  vm = VCG_Morphology(m12, mvcg, mbeat);

  d = struct();
  d.file = f;
  d.hz   = mvcg.hz;

  % ---- median 8 independent leads (order matters: I,II,V1..V6) ----
  d.median_I  = m12.I(:)';
  d.median_II = m12.II(:)';
  d.median_V1 = m12.V1(:)';
  d.median_V2 = m12.V2(:)';
  d.median_V3 = m12.V3(:)';
  d.median_V4 = m12.V4(:)';
  d.median_V5 = m12.V5(:)';
  d.median_V6 = m12.V6(:)';

  % ---- median VCG ----
  d.median_X  = mvcg.X(:)';
  d.median_Y  = mvcg.Y(:)';
  d.median_Z  = mvcg.Z(:)';
  d.median_VM = mvcg.VM(:)';

  % ---- fiducials (1-based) ----
  d.fid_Q    = nan2(mbeat.Q);
  d.fid_QRS  = nan2(mbeat.QRS);
  d.fid_S    = nan2(mbeat.S);
  d.fid_T    = nan2(mbeat.T);
  d.fid_Tend = nan2(mbeat.Tend);

  % ---- 42-field vcg_morph struct ----
  d.vcg_morph = obj2struct(vm);

  % ---- consistency check vs the existing pipeline golden ----
  pf = fullfile(refdir, sprintf('pipeline_%s.mat', strrep(f,'.xml','')));
  if exist(pf, 'file')
    P = load(pf);
    worst = compare_structs(P.vcg_morph, d.vcg_morph);
    fprintf('  %s : vcg_morph max|d| vs pipeline = %.3e\n', f, worst);
  else
    fprintf('  %s : (no pipeline golden to cross-check)\n', f);
  end

  if isempty(data); data = d; else; data(i) = d; end
end

save(fullfile(refdir, 'func_goldens_stage6b.mat'), 'data', '-v7');
fprintf('wrote func_goldens_stage6b.mat (%d examples)\n', numel(data));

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
      worst = max(worst, max(abs(va(:) - vb(:))));
    elseif (ischar(va) || isstring(va)) && ~strcmp(char(va), char(vb))
      fprintf(2, '    string mismatch %s: %s vs %s\n', fn{i}, char(va), char(vb));
    end
  end
end
