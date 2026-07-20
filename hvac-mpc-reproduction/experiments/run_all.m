%RUN_ALL  依次运行全部复现与扩展实验
%
%   exp1: 模型阶跃响应 (秒级)
%   exp2: EMPC 5 天闭环复现 (约 10 s)
%   exp3: DeePC vs EMPC 对比 (约 5-10 min, DeePC 每步解一个较大 LP)
%   exp4: DeePC 正则化敏感性扫描 (约 10-15 min)
%
%   结果 (png/csv/txt) 输出到 ../results/

function run_all()
t0 = tic;
fprintf('========== exp1: 阶跃响应 (论文 Fig.3) ==========\n');
exp1_step_response();

fprintf('\n========== exp2: EMPC 5 天闭环 (论文 Fig.4) ==========\n');
exp2_empc_5days();

fprintf('\n========== exp3: DeePC vs EMPC ==========\n');
exp3_deepc_vs_empc();

fprintf('\n========== exp4: DeePC 正则化敏感性 ==========\n');
exp4_regularization_sweep();

fprintf('\n全部实验完成, 总用时 %.1f 分钟。结果见 results/ 目录。\n', toc(t0)/60);
end
