%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage10b.m -- Capture MATLAB golden I/O for Stage-10b
% (alternative-option validation). The five non-default Annoparams options below
% are implemented in the port but golden-untested, because all four example ECGs
% use the defaults. This script re-runs the metric drivers / re-annotates under
% each override so the port can be diffed against MATLAB:
%
%   baseline_flag in {Tend,Qon,Avg}  -> GEH (saiqrst/mean_vector/vm_integral) AND
%                                       lead-morph (mean_vector_leadmorph)
%   origin_flag   in {Avg,Tend}      -> GEH only (shift_xyz peak/speed vectors)
%   transform_matrix_str='Dower'     -> ecgtransform X/Y/Z/VM
%   median_reanno_method='Std'       -> single median-beat heuristic re-annotation
%   align_flag='Rpeak'               -> Beats.medianloc median-beat window
%
% Strategy: run one default batch_calc per example (as gen_goldens_stage6c/6d do),
% then re-call VCG_Calc / Lead_Morphology / ecgtransform / Beats / medianloc with
% value-class copies of `ap` carrying the override. baseline_flag/origin_flag are
% downstream (fixed median beat -> just re-call the metric). transform/Std/Rpeak
% are upstream but still fixed-input re-calls on the default-run median objects,
% so no fresh batch_calc is needed.
%
% Std seam: batch_calc.m:290 scales ap.STend = round(ap.STend*medRR/100) BEFORE
% the single-beat re-annotation (Beats.m:85 then uses aps.STend as an absolute
% sample count). The port's Beats.annotate does NOT do this scaling, so we store
% the pre-scaled `std_stend` and the Python test passes it in.
%
% All fiducial/window indices are 1-based (the port stores 0-based; the test
% bridges +-1). 1-D arrays stored as rows. Writes a 1x4 struct array `data` to
% ../reference/func_goldens_stage10b.mat (-v7 so scipy.io.loadmat can read it).
% Does NOT touch the existing goldens.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage10b()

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
  mvcg  = batchout.medianvcg1;
  m12   = batchout.median_12L;
  mbeat = batchout.medianbeat;
  bf    = batchout.beats_final;
  fvcg  = batchout.filtered_vcg;   % vcg2 (medianloc uses this for CoV)

  d = struct();
  d.file = f;
  d.hz   = mvcg.hz;

  % ---- shared fixed median-beat inputs (downstream flags reuse these) ----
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

  d.median_X  = mvcg.X(:)';
  d.median_Y  = mvcg.Y(:)';
  d.median_Z  = mvcg.Z(:)';
  d.median_VM = mvcg.VM(:)';

  d.endspikes = nan2(mvcg.endspikes);

  d.fid_Q    = nan2(mbeat.Q);
  d.fid_QRS  = nan2(mbeat.QRS);
  d.fid_S    = nan2(mbeat.S);
  d.fid_T    = nan2(mbeat.T);
  d.fid_Tend = nan2(mbeat.Tend);

  % ---- rhythm inputs for align_flag (full-rhythm Beats + filtered VCG VM) ----
  d.bf_Q    = bf.Q(:)';
  d.bf_QRS  = bf.QRS(:)';
  d.bf_S    = bf.S(:)';
  d.bf_T    = bf.T(:)';
  d.bf_Tend = bf.Tend(:)';
  d.rhythm_VM = fvcg.VM(:)';
  d.medRR   = median(diff(bf.QRS));

  % ---- baseline_flag: GEH + lead-morph, on the SAME median beat ----
  d.geh_baseline_Tend = obj2struct(VCG_Calc(mvcg, mbeat, setflag(ap,'baseline_flag','Tend')));
  d.geh_baseline_Qon  = obj2struct(VCG_Calc(mvcg, mbeat, setflag(ap,'baseline_flag','Qon')));
  d.geh_baseline_Avg  = obj2struct(VCG_Calc(mvcg, mbeat, setflag(ap,'baseline_flag','Avg')));

  d.lm_baseline_Tend = obj2struct(Lead_Morphology(m12, mvcg, mbeat, setflag(ap,'baseline_flag','Tend')));
  d.lm_baseline_Qon  = obj2struct(Lead_Morphology(m12, mvcg, mbeat, setflag(ap,'baseline_flag','Qon')));
  d.lm_baseline_Avg  = obj2struct(Lead_Morphology(m12, mvcg, mbeat, setflag(ap,'baseline_flag','Avg')));

  % ---- origin_flag: GEH only ----
  d.geh_origin_Avg  = obj2struct(VCG_Calc(mvcg, mbeat, setflag(ap,'origin_flag','Avg')));
  d.geh_origin_Tend = obj2struct(VCG_Calc(mvcg, mbeat, setflag(ap,'origin_flag','Tend')));

  % ---- transform_matrix_str='Dower' leaf: ecgtransform on the median 12L ----
  [dX, dY, dZ, dVM] = ecgtransform(m12.I, m12.II, m12.V1, m12.V2, ...
                                   m12.V3, m12.V4, m12.V5, m12.V6, 'Dower');
  d.dower_X  = dX(:)';
  d.dower_Y  = dY(:)';
  d.dower_Z  = dZ(:)';
  d.dower_VM = dVM(:)';

  % ---- median_reanno_method='Std': heuristic single-beat re-annotation ----
  ap_std = ap;
  ap_std.median_reanno_method = 'Std';
  ap_std.STend = round(ap.STend * d.medRR / 100);   % batch_calc.m:290 scaling
  sb = Beats(mvcg, mbeat.QRS, ap_std);              % mbeat.QRS == medianQRS2
  d.std_Q     = nan2(sb.Q);
  d.std_QRS   = nan2(sb.QRS);
  d.std_S     = nan2(sb.S);
  d.std_T     = nan2(sb.T);
  d.std_Tend  = nan2(sb.Tend);
  d.std_stend = ap_std.STend;

  % ---- align_flag='Rpeak': median-beat window from the full rhythm ----
  ap_rp = ap;
  ap_rp.align_flag = 'Rpeak';
  [sB, eB, qon, qoff, toff] = bf.medianloc(fvcg, ap_rp);
  d.rp_startb = sB(:)';
  d.rp_endb   = eB(:)';
  d.rp_qonb   = qon(:)';
  d.rp_qoffb  = qoff(:)';
  d.rp_toffb  = toff(:)';

  if isempty(data); data = d; else; data(i) = d; end
  fprintf('  %s : captured (medRR=%.1f, std_stend=%d)\n', f, d.medRR, d.std_stend);
end

save(fullfile(refdir, 'func_goldens_stage10b.mat'), 'data', '-v7');
fprintf('wrote func_goldens_stage10b.mat (%d examples)\n', numel(data));

end


function a = setflag(a, field, value)
  % Annoparams is a MATLAB value class, so assigning to a local copy leaves the
  % caller's `ap` untouched -- each override is derived fresh from the default.
  a.(field) = value;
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
