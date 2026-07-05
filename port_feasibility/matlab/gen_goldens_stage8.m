%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_stage8.m -- Capture MATLAB golden I/O for Stage-8b
% (batch runner + AnnoResult). The three metric blocks (geh/lead_morph/vcg_morph)
% and the median beat are ALREADY golden via pipeline_example{1..4}.mat; Stage 8a
% golden-validated the self-produced median + metrics. What is NOT yet covered are
% the batchout SCALARS that AnnoResult exposes as its 23 info columns:
%   noise_hf/lf, hr_orig, NQRS_orig, num_samples, num_beats, num_*_removed,
%   correlation_test X/Y/Z (+ cross_corr = min), quality.prob_value/sum_se/
%   missing_lead, and the pacing_detected / num_paced_leads logic.
%
% Strategy: run one default batch_calc per example (as gen_goldens_stage10b does),
% build the AnnoResult exactly as braveheart_batch.m does, and capture:
%   - `header` (cellstr) ONCE, from AnnoResult.export_data() -- the full column
%     order/count so the port can assert structural parity.
%   - per-example numeric scalars (the new coverage).
%   - pacing_detected / num_paced_leads via the built AnnoResult (''->NaN).
%
% Empty cells ('') are stored as NaN via nan2(). date/time are nondeterministic
% and intentionally NOT captured. Writes a 1x4 struct array `data` plus a shared
% `header` cellstr to ../reference/func_goldens_stage8.mat (-v7 for scipy).
% Does NOT touch existing goldens.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_stage8()

proj   = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
cd(proj);
warning('off','all');
rng(12345);

examples = {'example1.xml','example2.xml','example3.xml','example4.xml'};
format   = 'muse_xml';

ap = Annoparams();
qp = Qualparams();

flags = struct;
flags.vcg_calc_flag   = 1;
flags.lead_morph_flag = 1;
flags.vcg_morph_flag  = 1;

data   = struct([]);
header = {};

for i = 1:numel(examples)
  f = examples{i};
  [~, basename, fext] = fileparts(f);
  ecg = ECG12(char(fullfile('Example ECGs', f)), 'muse_xml');
  batchout = batch_calc(ecg, [], [], [], [], [], ap, qp, 0, basename, []);

  [geh, lead_morph, vcg_morph] = module_output(batchout.median_12L, ...
      batchout.medianvcg1, batchout.medianbeat, ap, flags);

  % Build the AnnoResult exactly as braveheart_batch.m:361-363
  ar = AnnoResult(strcat(basename,fext), 'batch', format, ap, ecg, ...
      batchout.hr_orig, batchout.NQRS_orig, batchout.beats_final, ...
      batchout.beat_stats, batchout.correlation_test, batchout.noise, ...
      batchout.quality.prob_value, batchout.quality.sum_se, ...
      batchout.quality.missing_lead, batchout.lead_ispaced, ...
      geh, lead_morph, vcg_morph);

  % Full export header + row (structural check). Header is identical per example.
  result = AnnoResult({ar});
  [h, a] = result.export_data();
  if isempty(header); header = h; end

  bf = batchout.beats_final;
  ct = batchout.correlation_test;

  d = struct();
  d.file        = f;
  d.freq        = double(ecg.hz);
  d.num_samples = double(ecg.length());
  d.num_beats   = double(bf.length());
  d.NQRS_orig   = double(batchout.NQRS_orig);

  d.num_pvcs_removed     = double(length(bf.QRS_rem_pvc));
  d.num_outliers_removed = double(length(bf.QRS_rem_outlier));
  d.num_manual_removed   = double(length(bf.QRS_rem_manual));
  d.num_bad_removed      = double(length(bf.QRS_rem_bad));

  d.hr        = double(batchout.hr_orig);
  d.noise_hf  = double(batchout.noise(1));
  d.noise_lf  = double(batchout.noise(2));

  d.corr_X    = double(ct.X);
  d.corr_Y    = double(ct.Y);
  d.corr_Z    = double(ct.Z);
  d.cross_corr = double(min([ct.X ct.Y ct.Z]));

  d.quality_prob = double(batchout.quality.prob_value);
  d.sum_se       = nan2(batchout.quality.sum_se);
  d.missing_lead = double(batchout.quality.missing_lead);

  % Pacing logic result (''->NaN)
  d.pacing_detected = nan2(ar.pacing_detected{1});
  d.num_paced_leads = nan2(ar.num_paced_leads{1});

  % Quality flag vector (16) + counter -- for the check_ecg_list side file
  d.quality_vector  = double(batchout.quality.vector());
  d.quality_counter = double(batchout.quality.counter());

  d.num_cols = double(numel(a));

  if isempty(data); data = d; else; data(i) = d; end
  fprintf('  %s : hr=%.2f NQRS=%d nbeats=%d pac=%s cols=%d\n', ...
      f, d.hr, d.NQRS_orig, d.num_beats, num2str(d.pacing_detected), d.num_cols);
end

save(fullfile(refdir, 'func_goldens_stage8.mat'), 'data', 'header', '-v7');
fprintf('wrote func_goldens_stage8.mat (%d examples, %d header cols)\n', ...
    numel(data), numel(header));

end


function v = nan2(x)
  if isempty(x); v = NaN; else; v = double(x); end
end
