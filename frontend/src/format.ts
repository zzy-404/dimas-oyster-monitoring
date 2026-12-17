const STATUS_NAMES: Record<string, string> = {
  online: "在线",
  data_lag: "数据迟滞",
  offline: "离线",
  interface_error: "接口异常",
  unknown: "状态未知",
  normal: "正常",
  watch: "观察",
  warning: "警告",
  sensor_check: "传感器复核",
  uncertain: "待确认",
  not_assessed: "未评估",
  input_error: "输入错误",
  live: "真实监测",
  replay: "演示回放",
  pending: "待处理",
  approved: "已批准",
  rejected: "已拒绝",
};

export function formatMetric(value: number | null, digits: number): string {
  return value === null || !Number.isFinite(value) ? "—" : value.toFixed(digits);
}

export function formatShanghaiTime(value: string | null): string {
  if (!value) return "暂无上报";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "时间无效";
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(parsed);
}

export function formatShortTime(value: string): string {
  const parsed = new Date(value);
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(parsed);
}

export function statusLabel(value: string): string {
  return STATUS_NAMES[value] ?? value;
}

export function formatLatency(value: number | null): string {
  if (value === null) return "—";
  return value < 1000 ? `${value} ms` : `${(value / 1000).toFixed(1)} s`;
}
