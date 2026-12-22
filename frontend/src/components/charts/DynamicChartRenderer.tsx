import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ChartSpec, ForecastRun } from '@/types/api';

const TOOLTIP_STYLE = {
  backgroundColor: '#0D1322',
  border: '1px solid #2E3D5E',
  borderRadius: '10px',
  color: '#F1F5F9',
  fontSize: '12px',
};

const DEFAULT_COLORS = ['#3B82F6', '#8B5CF6', '#10B981', '#F59E0B', '#38BDF8'];

export function DynamicChartRenderer({ spec, height = 280 }: { spec: ChartSpec; height?: number }) {
  return (
    <div className="card-surface p-5">
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-textPrimary">{spec.title}</h3>
        {spec.subtitle && <p className="mt-0.5 font-mono text-[11px] text-textMuted">{spec.subtitle}</p>}
      </div>
      <div style={{ width: '100%', height }}>
        <ResponsiveContainer>
          {spec.type === 'bar' ? (
            <BarChart data={spec.data}>
              <CartesianGrid stroke="#1F2A44" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey={spec.x_key} stroke="#64748B" fontSize={12} tickLine={false} />
              <YAxis stroke="#64748B" fontSize={12} tickLine={false} axisLine={false} />
              <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: 'rgba(59,130,246,0.08)' }} />
              <Legend wrapperStyle={{ fontSize: '12px', color: '#94A3B8' }} />
              {spec.series.map((s, idx) => (
                <Bar
                  key={s.key}
                  dataKey={s.key}
                  name={s.label}
                  fill={s.color || DEFAULT_COLORS[idx % DEFAULT_COLORS.length]}
                  radius={[6, 6, 0, 0]}
                />
              ))}
            </BarChart>
          ) : spec.type === 'area' ? (
            <AreaChart data={spec.data}>
              <CartesianGrid stroke="#1F2A44" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey={spec.x_key} stroke="#64748B" fontSize={12} tickLine={false} />
              <YAxis stroke="#64748B" fontSize={12} tickLine={false} axisLine={false} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              {spec.series.map((s, idx) => {
                const color = s.color || DEFAULT_COLORS[idx % DEFAULT_COLORS.length];
                return (
                  <Area
                    key={s.key}
                    type="monotone"
                    dataKey={s.key}
                    name={s.label}
                    stroke={color}
                    fill={color}
                    fillOpacity={0.18}
                    strokeWidth={2}
                  />
                );
              })}
            </AreaChart>
          ) : spec.type === 'scatter' ? (
            <ScatterChart>
              <CartesianGrid stroke="#1F2A44" strokeDasharray="3 3" />
              <XAxis dataKey={spec.x_key} stroke="#64748B" fontSize={12} />
              <YAxis dataKey={spec.series[0]?.key} stroke="#64748B" fontSize={12} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Scatter data={spec.data} fill={spec.series[0]?.color || '#3B82F6'} />
            </ScatterChart>
          ) : (
            <LineChart data={spec.data}>
              <CartesianGrid stroke="#1F2A44" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey={spec.x_key} stroke="#64748B" fontSize={12} tickLine={false} />
              <YAxis stroke="#64748B" fontSize={12} tickLine={false} axisLine={false} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              {spec.series.map((s, idx) => (
                <Line
                  key={s.key}
                  type="monotone"
                  dataKey={s.key}
                  name={s.label}
                  stroke={s.color || DEFAULT_COLORS[idx % DEFAULT_COLORS.length]}
                  strokeWidth={2.5}
                  strokeDasharray={s.dashed ? '5 4' : undefined}
                  dot={{ r: 3 }}
                  activeDot={{ r: 5 }}
                />
              ))}
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function ForecastIntervalChart({ forecast }: { forecast: ForecastRun }) {
  const chartData = forecast.series.map((pt) => ({
    date: pt.date,
    actual: pt.actual ?? null,
    forecast: pt.forecast ?? null,
    band95: pt.ci_95_low != null && pt.ci_95_high != null ? [pt.ci_95_low, pt.ci_95_high] : null,
    band80: pt.ci_80_low != null && pt.ci_80_high != null ? [pt.ci_80_low, pt.ci_80_high] : null,
  }));

  return (
    <div style={{ width: '100%', height: 320 }}>
      <ResponsiveContainer>
        <ComposedChart data={chartData}>
          <CartesianGrid stroke="#1F2A44" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="date" stroke="#64748B" fontSize={12} tickLine={false} />
          <YAxis stroke="#64748B" fontSize={12} tickLine={false} axisLine={false} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Legend wrapperStyle={{ fontSize: '12px' }} />
          <Area dataKey="band95" name="95% CI" stroke="none" fill="#8B5CF6" fillOpacity={0.14} />
          <Area dataKey="band80" name="80% CI" stroke="none" fill="#3B82F6" fillOpacity={0.22} />
          <Line type="monotone" dataKey="actual" name="Historical Actual" stroke="#3B82F6" strokeWidth={2.5} dot={{ r: 3 }} />
          <Line type="monotone" dataKey="forecast" name="Forecast" stroke="#8B5CF6" strokeWidth={2.5} strokeDasharray="6 4" dot={{ r: 3 }} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function Sparkline({ data, color = '#3B82F6' }: { data: { label: string; value: number }[]; color?: string }) {
  return (
    <div className="h-10 w-24">
      <ResponsiveContainer>
        <AreaChart data={data}>
          <Area type="monotone" dataKey="value" stroke={color} fill={color} fillOpacity={0.18} strokeWidth={1.75} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
