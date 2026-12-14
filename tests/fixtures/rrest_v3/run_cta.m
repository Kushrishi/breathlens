addpath('RRest/RRest_v3.0/Algorithms/estimate_rr');
addpath('RRest/RRest_v3.0/Algorithms/fuse_rr');
W = csvread('windows.csv');
out = nan(size(W,1),1);
t = (0:239)'/4;
wins.t_start = 0; wins.t_end = 60;
for i = 1:size(W,1)
  rel.t = t; rel.v = W(i,:)'; rel.fs = 4;
  try
    r = CtA(rel, wins, struct()); out(i) = r.v(1);
  catch err
    out(i) = -1;  % Octave error (e.g. no extrema); MATLAB behaviour may differ
  end
end
fid = fopen('octave_cta.csv','w'); fprintf(fid, '%.17g\n', out); fclose(fid);
% smart fusion over consecutive triples
n = floor(size(W,1)/3); sf = nan(n,1);
for k = 1:n
  d.bw.t = 30; d.am.t = 30; d.fm.t = 30;
  d.bw.v = out(3*k-2); d.am.v = out(3*k-1); d.fm.v = out(3*k);
  r = SFu(d, struct()); sf(k) = r.v(1);
end
fid = fopen('octave_sfu.csv','w'); fprintf(fid, '%.17g\n', sf); fclose(fid);
disp(version());
