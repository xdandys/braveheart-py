% gen_goldens_extra.m -- goldens for the last stragglers (medfilt1, sgolay, polyfit)
function gen_goldens_extra()
proj='/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir='/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
cd(proj); rng(7);
d = load(fullfile(refdir,'func_goldens.mat'));
vm = d.vm(:);
E = struct();
E.vm = vm';

% medfilt1: odd and even window (even length differs across implementations)
E.medfilt1_5  = medfilt1(vm,5)';
E.medfilt1_6  = medfilt1(vm,6)';
E.medfilt1_11 = medfilt1(vm,11)';

% sgolay: order 4, two odd frame lengths; capture full differentiation matrix g
for fl = [11 21]
  [b,g] = sgolay(4, fl);
  E.(sprintf('sgolay_b_%d',fl)) = b;
  E.(sprintf('sgolay_g_%d',fl)) = g;          % columns 1..order+1 = 0th..4th deriv filters
  % the actual usage: 1st-derivative via conv(signal, -g(:,2), 'same')
  E.(sprintf('sgolay_deriv1_%d',fl)) = conv(vm, -g(:,2), 'same')';
end

% polyfit deg 1 and deg 3 on a real segment
x = (1:numel(vm))';
E.polyfit_x = x';
E.polyfit_p1 = polyfit(x, vm, 1);
E.polyfit_p3 = polyfit(x, vm, 3);

save(fullfile(refdir,'func_goldens_extra.mat'), '-struct','E','-v7');
fprintf('saved func_goldens_extra.mat (%d fields)\n', numel(fieldnames(E)));
end
