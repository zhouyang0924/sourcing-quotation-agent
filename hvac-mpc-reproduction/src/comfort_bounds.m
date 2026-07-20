function [ymin, ymax] = comfort_bounds(t_hours)
%COMFORT_BOUNDS  时变室温舒适区间 (论文式(9f)/(9g), Fig.4 上图)
%
%   [ymin,ymax] = comfort_bounds(t_hours)
%
%   论文: "The constraints indicate that during night time the temperature
%   is allowed to be lower than at day time."
%   白天 (06:00-22:00) 下限 21 degC, 夜间下限 19 degC; 上限恒为 24 degC。

t = t_hours(:);
h = mod(t, 24);

is_day = (h >= 6) & (h < 22);

ymin = 19 * ones(size(t));
ymin(is_day) = 21;

ymax = 24 * ones(size(t));
end
