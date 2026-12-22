import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, TrendingUp } from 'lucide-react';
import { USE_DEV_FIXTURES } from '@/api/client';
import { nexoraApi } from '@/api/nexoraApi';
import { ForecastIntervalChart } from '@/components/charts/DynamicChartRenderer';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  InfoBanner,
  PageHeader,
  StatusBadge,
} from '@/components/ui/Primitives';
import { useAppContext } from '@/context/AppContext';
import { formatCurrency } from '@/lib/utils';

export function ForecastingPage() {
  const { activeWorkspace } = useAppContext();
  const wsId = activeWorkspace?.id;
  const [horizon, setHorizon] = useState(4);
  const [frequency, setFrequency] = useState<'D' | 'W' | 'M' | 'Q'>('M');
  const [notice, setNotice] = useState<string | null>(null);

  const forecastsQuery = useQuery({
    queryKey: ['forecasts', wsId],
    queryFn: () => nexoraApi.listForecasts(wsId!),
    enabled: !!wsId,
  });

  const forecast = forecastsQuery.data?.[0] ?? null;

  const onRun = () => {
    if (USE_DEV_FIXTURES) {
      setNotice('Live ARIMA/ETS forecasting executes on the Phase 6 Statsmodels backend. Showing sample forecast run.');
      return;
    }
    setNotice('Select a validated dataset with a continuous date column to execute.');
  };

  return (
    <div>
      <PageHeader
        title="Predictive Forecasting"
        subtitle="Time-series validation, baseline benchmarking, ARIMA/ETS models, and 80%/95% prediction intervals."
      />

      <Card className="mb-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="mb-1 block text-xs text-textMuted">Date Column</label>
            <input
              defaultValue={forecast?.date_column ?? 'order_date'}
              className="w-full rounded-lg border border-borderSubtle bg-elevated px-3 py-2 font-mono text-xs text-textPrimary"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-textMuted">Target Metric</label>
            <input
              defaultValue={forecast?.target_column ?? 'revenue'}
              className="w-full rounded-lg border border-borderSubtle bg-elevated px-3 py-2 font-mono text-xs text-textPrimary"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-textMuted">Frequency / Horizon</label>
            <div className="flex gap-2">
              <select
                value={frequency}
                onChange={(e) => setFrequency(e.target.value as 'D' | 'W' | 'M' | 'Q')}
                className="w-24 rounded-lg border border-borderSubtle bg-elevated px-2.5 py-2 text-xs text-textPrimary"
              >
                <option value="D">Daily</option>
                <option value="W">Weekly</option>
                <option value="M">Monthly</option>
                <option value="Q">Quarterly</option>
              </select>
              <input
                type="number"
                min={1}
                max={24}
                value={horizon}
                onChange={(e) => setHorizon(Number(e.target.value))}
                className="w-full rounded-lg border border-borderSubtle bg-elevated px-3 py-2 text-xs tabular-nums text-textPrimary"
              />
            </div>
          </div>
          <div className="flex items-end">
            <Button onClick={onRun} className="w-full">
              <TrendingUp className="h-4 w-4" />
              Run Forecast
            </Button>
          </div>
        </div>
        {notice && <InfoBanner className="mt-4">{notice}</InfoBanner>}
      </Card>

      {!forecast ? (
        <EmptyState
          icon={TrendingUp}
          title="No forecast runs yet"
          description="Upload a time-series dataset and run a forecast to compare baseline vs. statistical error metrics."
        />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <p className="text-xs uppercase tracking-wider text-textMuted">Selected Model</p>
              <div className="mt-2 flex items-center gap-2">
                <span className="font-mono text-xl font-bold uppercase text-textPrimary">{forecast.selected_model}</span>
                <StatusBadge status={forecast.status} />
              </div>
              <p className="mt-1 text-xs text-textSecondary">vs. {forecast.metrics.baseline_model ?? 'baseline'}</p>
            </Card>
            <Card>
              <p className="text-xs uppercase tracking-wider text-textMuted">MAE (Holdout)</p>
              <p className="mt-2 text-2xl font-bold text-textPrimary tabular-nums">
                {forecast.metrics.mae != null ? formatCurrency(forecast.metrics.mae) : '—'}
              </p>
              {forecast.metrics.baseline_mae != null && (
                <p className="mt-1 text-xs text-emerald-400">
                  Baseline: {formatCurrency(forecast.metrics.baseline_mae)}
                </p>
              )}
            </Card>
            <Card>
              <p className="text-xs uppercase tracking-wider text-textMuted">RMSE (Holdout)</p>
              <p className="mt-2 text-2xl font-bold text-textPrimary tabular-nums">
                {forecast.metrics.rmse != null ? formatCurrency(forecast.metrics.rmse) : '—'}
              </p>
            </Card>
            <Card>
              <p className="text-xs uppercase tracking-wider text-textMuted">MAPE</p>
              <p className="mt-2 text-2xl font-bold text-textPrimary tabular-nums">
                {forecast.metrics.mape != null ? `${forecast.metrics.mape.toFixed(1)}%` : '—'}
              </p>
              <Badge tone="blue" className="mt-1">80% &amp; 95% intervals</Badge>
            </Card>
          </div>

          <Card>
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-textPrimary">Historical Actuals &amp; Forecast Trajectory</h2>
                <p className="font-mono text-[11px] text-textMuted">{forecast.id} · {forecast.target_column} ({forecast.frequency})</p>
              </div>
            </div>
            <ForecastIntervalChart forecast={forecast} />
          </Card>

          <div className="grid gap-6 md:grid-cols-2">
            <Card>
              <h3 className="mb-3 text-sm font-semibold text-textPrimary">Model Assumptions</h3>
              <ul className="space-y-2 text-xs text-textSecondary">
                {forecast.assumptions.map((a, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="text-accentBlue">•</span>
                    <span>{a}</span>
                  </li>
                ))}
              </ul>
            </Card>
            <Card>
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-textPrimary">
                <AlertTriangle className="h-4 w-4 text-amber-400" />
                Limitations &amp; Caveats
              </h3>
              <ul className="space-y-2 text-xs text-textSecondary">
                {forecast.limitations.map((l, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="text-amber-400">•</span>
                    <span>{l}</span>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
