function price = make_price(t_hours, seed)
%MAKE_PRICE  合成 Nordpool 风格日前电价 (EUR/MWh), 逐小时恒定
%
%   price = make_price(t_hours, seed)  ->  K x 1 (EUR/MWh)
%
%   论文使用 Nordpool 西丹麦 (DK1) 2011-01-20 起 5 天的日前现货电价
%   (Fig.4 中图, 量程约 30-80 EUR/MWh): 夜间低谷、早晚双峰。
%   历史电价不便随代码分发, 这里按同样统计特征合成一条确定性序列;
%   若拿到真实 Nordpool CSV, 可用 load_price_csv 直接替换 (格式见 README)。

if nargin < 2, seed = 20110120; end

t  = t_hours(:);
hr = floor(t);                    % 电价按整小时更新
h  = mod(hr, 24);
dy = floor(hr / 24);

gauss = @(x, mu, sg) exp(-(x - mu).^2 ./ (2 * sg^2));

base    = 44 ...
        + 26 * gauss(h,  9.0, 2.2) ...          % 早高峰
        + 22 * gauss(h, 18.5, 2.4) ...          % 晚高峰
        - 12 * gauss(h,  3.5, 2.8);             % 深夜低谷

% 日间波动 (风电出力变化的日尺度效应) + 逐小时噪声
day_mod = 1 + 0.12 * sin(2*pi*dy/5 + 0.7) ;
nhr     = max(hr) + 1;
noise_h = 3.0 * prng(nhr, seed, 'normal');
noise   = noise_h(hr + 1);

price = base .* day_mod + noise;
price = min(max(price, 28), 82);
end
