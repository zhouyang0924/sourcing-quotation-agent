function price = load_price_csv(csv_path, t_hours)
%LOAD_PRICE_CSV  读取逐小时电价 CSV 并映射到仿真时间网格
%
%   price = load_price_csv(csv_path, t_hours)
%     csv_path : CSV 文件, 两列: hour_dk (ISO 时间, 忽略), spot_price_eur_mwh
%     t_hours  : K x 1 仿真时刻 (小时, 从 0 开始)
%
%   电价按小时保持恒定 (论文: "electricity prices are available in one
%   hour intervals"), 采样时刻落在哪个小时就取该小时的电价。
%   仓库自带 dataset/elspot_dk1_2011-01-20_7days.csv:
%   Nordpool 西丹麦 DK1 日前现货电价, 2011-01-20 起 7 天
%   (论文 Fig.4 场景的真实起始日期), 来源: api.energidataservice.dk

fid = fopen(csv_path, 'r');
assert(fid > 0, 'load_price_csv: cannot open %s', csv_path);
fgetl(fid);                                   % 跳过表头
vals = [];
while true
    ln = fgetl(fid);
    if ~ischar(ln), break; end
    c = strsplit(ln, ',');
    vals(end+1, 1) = str2double(c{2});        %#ok<AGROW>
end
fclose(fid);

hr = floor(t_hours(:)) + 1;                   % 1-based 小时索引
assert(max(hr) <= numel(vals), ...
       'load_price_csv: need %d hourly records, file has %d', max(hr), numel(vals));
price = vals(hr);
end
