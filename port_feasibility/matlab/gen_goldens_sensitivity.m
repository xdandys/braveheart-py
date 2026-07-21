%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_sensitivity.m -- Capture the MATLAB golden for the fiducial
% sensitivity analysis (geh_sensitivity.m), the compute behind the GUI
% "Sensitivity" button (sensitivity_analysis_button_Callback, braveheart_gui.m).
%
% Mirrors gen_goldens_stage6b.m: batch_calc -> batchout.{medianvcg1,medianbeat},
% then geh_sensitivity(csv, medianvcg1, medianbeat, ap, step) writes the full
% Q/S/Tend sweep + per-column stats as a CSV. The Python port reconstructs the
% SAME median VCG + median beat from pipeline_example{i}.mat (the arrays
% tests/metrics/test_geh.py already validates to 1e-11) and diffs its own
% build_sensitivity_table numeric cells against these CSVs.
%
% step is fixed at 5 samples (hz-independent) so the golden is deterministic.
% Writes tests/data/goldens/sensitivity_example{i}.csv. Does NOT touch any
% existing golden.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_sensitivity()

proj    = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
goldens = '/media/nas/projekty/biopokusy/utils/braveheart_python/tests/data/goldens';
cd(proj);
warning('off','all');
rng(12345);

examples = {'example1.xml','example2.xml','example3.xml','example4.xml'};
step = 5;

ap = Annoparams();
qp = Qualparams();

for i = 1:numel(examples)
  f = examples{i};
  try
    ecg = ECG12(char(fullfile('Example ECGs', f)), 'muse_xml');
    batchout = batch_calc(ecg, [], [], [], [], [], ap, qp, 0, f, []);
    mvcg  = batchout.medianvcg1;
    mbeat = batchout.medianbeat;

    csv = fullfile(goldens, sprintf('sensitivity_%s.csv', strrep(f,'.xml','')));
    geh_sensitivity(csv, mvcg, mbeat, ap, step);
    fprintf('  %s : wrote %s (step=%d)\n', f, csv, step);
  catch err
    fprintf(2, '  %s : SKIPPED (%s)\n', f, err.message);
  end
end

fprintf('done\n');

end
