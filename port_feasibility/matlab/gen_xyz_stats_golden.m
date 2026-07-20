%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_xyz_stats_golden.m -- Capture the MATLAB golden for the X/Y/Z Stats figure's
% per-beat SVG/SAI compute block (PORTING-GUI.md H1, metrics/xyz_stats.py).
%
% Oracle: the two per-beat loops of xyz_stats.m:52-76 (SAI via saiqrst + SVG via
% sample_time*trapz) over each pipeline_example{1..4} default batch_calc result --
% the same `filtered_vcg` + `beats_final` the port's Controller feeds to
% xyz_beat_stats (state.vcg / state.beats). We capture the INPUTS the port will feed
% (vcg X/Y/Z/VM, beats Q/QRS/S/Tend 1-based, sample_time, baseline_flag) alongside
% the 7 output arrays, so the Python test pins the transform itself, independent of
% the (separately golden) upstream pipeline.
%
% Writes a 1x4 struct array `data` to
% ../../tests/data/goldens/xyz_stats.mat (-v7 for scipy). Does NOT touch other goldens.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_xyz_stats_golden()

proj = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
out  = '/media/nas/projekty/biopokusy/utils/braveheart_python/tests/data/goldens/xyz_stats.mat';
cd(proj);
warning('off','all');
rng(12345);

examples = {'example1.xml','example2.xml','example3.xml','example4.xml'};

ap = Annoparams();
qp = Qualparams();

data = struct([]);

for i = 1:numel(examples)
  f = examples{i};
  [~, basename, ~] = fileparts(f);
  ecg = ECG12(char(fullfile('Example ECGs', f)), 'muse_xml');
  batchout = batch_calc(ecg, [], [], [], [], [], ap, qp, 0, basename, []);

  vcg   = batchout.filtered_vcg;   % == port state.vcg (Controller passes this)
  beats = batchout.beats_final;    % == port state.beats

  Q    = beats.Q;
  R    = beats.QRS;
  S    = beats.S;
  Tend = beats.Tend;
  N    = length(R);

  sample_time  = 1000 / vcg.hz;
  baseline_flag = ap.baseline_flag;

  svg_x = nan(1,N); svg_y = nan(1,N); svg_z = nan(1,N);
  sai_x = nan(1,N); sai_y = nan(1,N); sai_z = nan(1,N); sai_vm = nan(1,N);

  for j = 1:N
    if ~isnan(Tend(j)) && ~isnan(Q(j))
      [sai_x(j), sai_y(j), sai_z(j), sai_vm(j)] = saiqrst( ...
          vcg.X(Q(j):Tend(j)), vcg.Y(Q(j):Tend(j)), ...
          vcg.Z(Q(j):Tend(j)), vcg.VM(Q(j):Tend(j)), sample_time, baseline_flag);
      svg_x(j) = sample_time * trapz(vcg.X(Q(j):Tend(j)));
      svg_y(j) = sample_time * trapz(vcg.Y(Q(j):Tend(j)));
      svg_z(j) = sample_time * trapz(vcg.Z(Q(j):Tend(j)));
    end
  end

  d = struct();
  d.file          = f;
  d.hz            = double(vcg.hz);
  d.sample_time   = double(sample_time);
  d.baseline_flag = char(baseline_flag);
  % Inputs (1-based fiducials, as MATLAB stores them):
  d.vcg_X = double(vcg.X(:)');
  d.vcg_Y = double(vcg.Y(:)');
  d.vcg_Z = double(vcg.Z(:)');
  d.vcg_VM = double(vcg.VM(:)');
  d.Q     = double(Q(:)');
  d.R     = double(R(:)');
  d.S     = double(S(:)');
  d.Tend  = double(Tend(:)');
  % Expected outputs:
  d.svg_x = svg_x;  d.svg_y = svg_y;  d.svg_z = svg_z;
  d.sai_x = sai_x;  d.sai_y = sai_y;  d.sai_z = sai_z;  d.sai_vm = sai_vm;

  if isempty(data); data = d; else; data(i) = d; end %#ok<AGROW>
end

save(out, 'data', '-v7');
fprintf('Wrote %s (%d examples)\n', out, numel(data));

end
