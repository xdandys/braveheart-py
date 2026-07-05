%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage11.m -- Capture MATLAB golden I/O for the Stage-11 resilience
% branch (the 3 FIXME.md bugs found on the real 200 Hz EDF corpus). These branches
% are never exercised by the clean 500 Hz MUSE examples, so no golden exists yet.
%
% Two tiers:
%   (A) Function-level pins for the two leaf fixes, deterministic small inputs:
%       - deriv5 / deriv2nd5 on N<5 vectors -> all-NaN (Bug #3, matches deriv5.m).
%       - conv(x,k,'same') with len(k) > len(x) -> length-len(x) result (Bug #1,
%         the MATLAB semantics the port's _conv_same_matlab replicates).
%   (B) End-to-end AnnoResult rows for the 4 failing EDFs at
%       wavelet_level_highpass = 9, built exactly as braveheart_batch.m does
%       (batch_calc -> module_output per-module try/allnan -> AnnoResult), plus the
%       per-beat fiducials (Bug #2) and the per-module isnan flags (e.g. VCG-morph
%       NaN on 133530). row_num[c] = the numeric value of export cell c (char cells
%       -> str2double -> NaN, so the ~7 string columns and the two space-joined
%       loop-normal vectors come back NaN and are compared separately / skipped by
%       the port test). Loop-normal vectors are parsed to 1x3 doubles.
%
% All indices 1-based (port stores 0-based; the tests bridge +/-1). Writes
% ../reference/func_goldens_stage11.mat (-v7 for scipy). Does NOT touch existing
% goldens.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage11()

proj    = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir  = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
datadir = '/media/nas/projekty/biopokusy/utils/braveheart_python/_temp_test_batch';
cd(proj);
warning('off','all');
rng(12345);

% ============================ (A) function-level pins ============================
G = struct();
G.deriv5_n3_in   = [1.5 -2.5 3.5];
G.deriv5_n3_t    = row(deriv5(G.deriv5_n3_in, 't'));
G.deriv5_n3_p    = row(deriv5(G.deriv5_n3_in, 'p'));
G.deriv2nd5_n3_t = row(deriv2nd5(G.deriv5_n3_in, 't'));
G.deriv2nd5_n3_p = row(deriv2nd5(G.deriv5_n3_in, 'p'));

G.deriv5_n4_in   = [1.5 -2.5 3.5 0.5];
G.deriv5_n4_t    = row(deriv5(G.deriv5_n4_in, 't'));
G.deriv5_n4_p    = row(deriv5(G.deriv5_n4_in, 'p'));
G.deriv2nd5_n4_t = row(deriv2nd5(G.deriv5_n4_in, 't'));
G.deriv2nd5_n4_p = row(deriv2nd5(G.deriv5_n4_in, 'p'));

% conv 'same' with kernel longer than the signal (the Bug #1 regime)
G.convsame_x   = [1 2 3];
G.convsame_k   = [1 2 3 4 5];
G.convsame_out = row(conv(G.convsame_x, G.convsame_k, 'same'));

% ============================ (B) end-to-end 4 files ============================
files  = {'converted_20250831_133530.edf', ...    % Bug #1 baseline_shift_hfs
          'converted_20250831_190030.edf', ...    % Bug #2 wave_start2 all-NaN
          'converted_20250831_200030.edf', ...    % Bug #3 deriv5 short window
          'converted_20250831_215220.edf'};       % Bug #2 again
format = 'edf';

ap = Annoparams();
ap.wavelet_level_highpass = 9;
qp = Qualparams();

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
    batchout = batch_calc(ecg, [], [], [], [], [], ap, qp, 0, char(basename), []);

    [geh, lead_morph, vcg_morph] = module_output(batchout.median_12L, ...
        batchout.medianvcg1, batchout.medianbeat, ap, flags);

    ar = AnnoResult(strcat(basename, fext), 'batch', format, ap, ecg, ...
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
        rn(c) = str2double(v);   % NaN for non-pure-numeric strings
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
    d.ok = 1;
  catch ME
    d.err = ME.message;
    d.ok  = 0;
  end
  data(i) = d;
  fprintf('  %-32s ok=%d nbeats=%d vcgmorph_nan=%s\n', f, d.ok, numel(d.QRS), ...
      num2str(d.vcg_morph_isnan));
end

save(fullfile(refdir, 'func_goldens_stage11.mat'), 'data', 'header', 'G', '-v7');
fprintf('wrote func_goldens_stage11.mat (%d files, %d header cols, %d ok)\n', ...
    numel(data), numel(header), sum([data.ok]));

end


% ----------------------------------------------------------------------------------
function r = row(x)
  r = double(x(:)');
end

function d = empty_record()
  d = struct('file', '', 'freq', NaN, 'row_num', [], ...
      'qrs_loop_normal', [NaN NaN NaN], 't_loop_normal', [NaN NaN NaN], ...
      'Q', [], 'QRS', [], 'S', [], 'T', [], 'Tend', [], ...
      'geh_isnan', NaN, 'lead_morph_isnan', NaN, 'vcg_morph_isnan', NaN, ...
      'err', '', 'ok', 0);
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
