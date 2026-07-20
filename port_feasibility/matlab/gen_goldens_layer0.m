%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% gen_goldens_layer0.m -- Capture MATLAB golden I/O for the Stage-2 Layer-0 leaf
% math functions (those with NO golden in func_goldens.mat). Run from BRAVEHEART
% "original/" dir with that dir on the path. Writes ../reference/func_goldens_layer0.mat
% (-v7 so scipy.io.loadmat can read it). Does NOT touch the existing goldens.
%
% Inputs come from the example1 headless pipeline (real median VCG + 12L median
% beat + raw VCG). Fiducial-like indices are chosen deterministically from the
% median-beat length N so the goldens are reproducible and independent of the
% annotator, while still exercising the load-bearing 1-based index arithmetic.
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

function gen_goldens_layer0()

proj   = '/media/nas/projekty/biopokusy/utils/braveheart_python/original';
refdir = '/media/nas/projekty/biopokusy/utils/braveheart_python/port_feasibility/reference';
cd(proj);
warning('off','all');
rng(12345);

ap = Annoparams();
qp = Qualparams();

ecg = ECG12(char(fullfile('Example ECGs', 'example1.xml')), 'muse_xml');
batchout = batch_calc(ecg, [], [], [], [], [], ap, qp, 0, 'example1.xml', []);
mvcg = batchout.medianvcg1;     % median VCG (X,Y,Z,VM ~284 samples @ 500 Hz)
m12  = batchout.median_12L;     % median 12L ECG (measured leads)
rvcg = batchout.vcg_raw;        % full-length raw VCG (~5000 samples)

F = struct();

% ---- shared inputs ----
X = mvcg.X(:); Y = mvcg.Y(:); Z = mvcg.Z(:); VM = mvcg.VM(:);
N = numel(VM);
hz = mvcg.hz;
st = 1000 / hz;                 % sample_time in ms
F.X = X'; F.Y = Y'; F.Z = Z'; F.VM = VM'; F.N = N; F.hz = hz; F.sample_time = st;

% Deterministic fiducial-like 1-based indices (valid interior indices for N).
q    = 10;
qrs  = round(N * 0.15);
s    = round(N * 0.35);
tp   = round(N * 0.75);
tend = N - 5;
qend = s;
fidpts = [q qrs s tp tend];
F.q = q; F.qrs = qrs; F.s = s; F.t = tp; F.tend = tend; F.qend = qend; F.fidpts = fidpts;

% ================= transforms =================
F.kors  = korsmatrix();
F.dower = dowermatrix();

% 8 measured leads from the median 12L (order [V1..V6 I II] matches the matrices)
L1 = m12.I(:); L2 = m12.II(:);
V1 = m12.V1(:); V2 = m12.V2(:); V3 = m12.V3(:);
V4 = m12.V4(:); V5 = m12.V5(:); V6 = m12.V6(:);
F.leads_I = L1'; F.leads_II = L2';
F.leads_V1 = V1'; F.leads_V2 = V2'; F.leads_V3 = V3';
F.leads_V4 = V4'; F.leads_V5 = V5'; F.leads_V6 = V6';
[xk,yk,zk,vmk] = ecgtransform(L1,L2,V1,V2,V3,V4,V5,V6,'Kors');
F.ecgtransform_kors_X = xk'; F.ecgtransform_kors_Y = yk';
F.ecgtransform_kors_Z = zk'; F.ecgtransform_kors_VM = vmk';
[xd,yd,zd,vmd] = ecgtransform(L1,L2,V1,V2,V3,V4,V5,V6,'Dower');
F.ecgtransform_dower_X = xd'; F.ecgtransform_dower_Y = yd';
F.ecgtransform_dower_Z = zd'; F.ecgtransform_dower_VM = vmd';

% ================= geometry =================
% azel2xyz / xyz2azel on a fixed point, plus a round-trip.
F.azel_r = 1.3; F.azel_az = 37.0; F.azel_el = 62.0;
[ax,ay,az] = azel2xyz(1.3, 37.0, 62.0);
F.azel2xyz = [ax ay az];
[rr,raz,rel] = xyz2azel(ax, ay, az);
F.xyz2azel_roundtrip = [rr raz rel];
F.xyz2azel_pt = [0.4 -0.7 0.55];
[rr2,raz2,rel2] = xyz2azel(0.4, -0.7, 0.55);
F.xyz2azel = [rr2 raz2 rel2];
[vel,vaz,vmag] = vector(0.4, -0.7, 0.55);
F.vector = [vel vaz vmag];
F.dihedral_n1 = [1 0 0]; F.dihedral_n2 = [0.3 0.8 -0.2];
F.dihedral = dihedral([1 0 0], [0.3 0.8 -0.2]);
% spatial_angle: full 0-180 deg angle between two vectors, the GUI's
% converter formula (braveheart_gui.m:5360) -- rad2deg(atan2(norm(cross),dot)).
F.spatial_angle_v1 = [1 0 0]; F.spatial_angle_v2 = [0.3 0.8 -0.2];
F.spatial_angle = rad2deg(atan2(norm(cross(F.spatial_angle_v1, F.spatial_angle_v2)), ...
    dot(F.spatial_angle_v1, F.spatial_angle_v2)));
F.center_of_mass = center_of_mass(VM);
F.ecg_axis_args = [0.8 -0.3 0.6 -0.5];
F.ecg_axis = ecg_axis(0.8, -0.3, 0.6, -0.5);

% loop_rotation_dir on the median loop with the nominal viewing basis.
normal = [-1 0 0]; horizontal = [0 0 -1]; vertical = [0 -1 0]; thr = 0.1;
F.lrd_normal = normal; F.lrd_horizontal = horizontal; F.lrd_vertical = vertical; F.lrd_threshold = thr;
[dirn, sarea] = loop_rotation_dir(X, Y, Z, normal, horizontal, vertical, thr);
F.loop_rotation_dir_direction = char(dirn);
F.loop_rotation_dir_signed_area = sarea;

% ================= vectors / integration =================
[xqm,yqm,zqm,xtm,ytm,ztm] = max_vector(X,Y,Z,0,0,0,st,qend);
F.max_vector = [xqm yqm zqm xtm ytm ztm];

for bf = {'zero_baseline','Avg'}
    tag = bf{1};
    [xqM,xtM,yqM,ytM,zqM,ztM] = mean_vector(X,Y,Z,st,qend,tag);
    F.(sprintf('mean_vector_%s', tag)) = [xqM xtM yqM ytM zqM ztM];
    [qa,ta] = mean_vector_leadmorph(X,st,fidpts,tag);
    F.(sprintf('mean_vector_leadmorph_%s', tag)) = [qa ta];
    [sx,sy,sz,sv] = saiqrst(X,Y,Z,VM,st,tag);
    F.(sprintf('saiqrst_%s', tag)) = [sx sy sz sv];
    [va,vqa,vta] = vm_integral(VM,qend,st,tag);
    F.(sprintf('vm_integral_%s', tag)) = [va vqa vta];
end

% min_max_locs on the VM speed signal (deriv5) within [q, tend], blanking B=5.
speed = deriv5(VM,'t');
speed(isnan(speed)) = 0;
Bp = 5;
[Mx, Mn, medv] = min_max_locs(speed, q, tend, Bp, hz);
F.min_max_locs_start = q; F.min_max_locs_stop = tend; F.min_max_locs_B = Bp;
F.min_max_max = [Mx.val Mx.loc_samp Mx.loc_samp_st Mx.loc_time Mx.loc_time1 Mx.loc_time2];
F.min_max_min = [Mn.val Mn.loc_samp Mn.loc_samp_st Mn.loc_time Mn.loc_time1 Mn.loc_time2];
F.min_max_median = medv;

% shift_xyz on the median loop for each origin flag.
for of = {'Avg','Tend','zero_origin'}
    tag = of{1};
    [xm,ym,zm,xs,ys,zs,~,~,~,xsh,ysh,zsh] = shift_xyz(X,Y,Z,tag);
    F.(sprintf('shift_xyz_%s_mid', tag)) = [xm ym zm];
    F.(sprintf('shift_xyz_%s_x', tag)) = xs';
    F.(sprintf('shift_xyz_%s_shift', tag)) = [xsh ysh zsh];
end

% ================= curves =================
F.curve_length_all = curve_length(X,Y,Z,1,N);
F.curve_length_qt  = curve_length(X,Y,Z,q,tend);

% norm_corr on two equal-length beats extracted from the median VM. (MATLAB's
% norm_corr errors on unequal lengths at its isnan guard, so only the
% same-length path is a valid call.)
r = round(N*0.5);
beatA = VM(1:r); beatB = VM(r+1:2*r);
F.norm_corr_a = beatA'; F.norm_corr_b = beatB';
F.norm_corr = norm_corr(beatA, beatB);

% resamp_loc for a couple of rate pairs.
F.resamp_loc_250 = resamp_loc(500, 250, 100);
F.resamp_loc_997 = resamp_loc(500, 997, 100);
F.resamp_loc_same = resamp_loc(500, 500, 137);

% medianbeat on the raw VM with beat windows that exercise all three branches
% (interior, start-underflow, end-overflow).
rvm = rvcg.VM(:);
[QRSpk, ~, ~] = findpeakswavelet(rvm, 150, 500, 95, 'sym4');
QRSpk = double(QRSpk(:));
startb = QRSpk - 100;
endb   = QRSpk + 183;
F.medianbeat_signal = rvm';
F.medianbeat_startb = startb';
F.medianbeat_endb   = endb';
[medb, bsig] = medianbeat(rvm, startb, endb);
F.medianbeat_medbeat = medb(:)';
F.medianbeat_beatsig = bsig;

save(fullfile(refdir,'func_goldens_layer0.mat'), '-struct','F','-v7');
fprintf('func_goldens_layer0 saved (%d fields), N=%d hz=%d\n', numel(fieldnames(F)), N, hz);

end
