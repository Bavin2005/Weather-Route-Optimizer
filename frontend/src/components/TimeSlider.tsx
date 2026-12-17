import { formatDateTime } from "../lib";

interface Props {
  start: string;
  hours: number;
  value: number;
  onChange: (h: number) => void;
}

export function TimeSlider({ start, hours, value, onChange }: Props) {
  const at = new Date(new Date(start).getTime() + value * 3_600_000);
  return (
    <div className="slider">
      <div className="slider-head">
        <strong>Weather heatmap</strong>
        <span>{value === 0 ? "At departure" : `+${value} h`} · {formatDateTime(at)}</span>
      </div>
      <input
        type="range"
        min={0}
        max={hours}
        step={1}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        aria-label="Forecast hour after departure"
      />
      <div className="slider-scale"><span>0 h</span><span>12 h</span><span>24 h</span><span>36 h</span><span>48 h</span></div>
    </div>
  );
}
