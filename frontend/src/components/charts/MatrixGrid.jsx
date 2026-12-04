import { useChartPalette } from "../../context/ThemeContext";

/**
 * Confusion matrix as a table: rows = reference (true) class, columns = predicted class. Cell
 * shading is the share of the row (recall view) on a single-hue sequential ramp; the count is
 * always printed, so colour is never the only carrier.
 */
export default function MatrixGrid({ labels, matrix, caption }) {
  const palette = useChartPalette();
  if (!Array.isArray(matrix) || !matrix.length || matrix.length !== labels.length) return null;
  const ramp = palette.sequential;
  const rowTotals = matrix.map((row) => row.reduce((sum, value) => sum + Number(value || 0), 0));
  const shade = (share) => ramp[Math.min(ramp.length - 1, Math.floor(share * (ramp.length - 0.0001)))];
  const ink = (share) => (share >= 0.55 ? "#ffffff" : "var(--text)");
  return (
    <div className="table-scroll matrix-scroll" tabIndex={0} role="region" aria-label={caption}>
      <table className="matrix">
        <caption className="matrix__caption">{caption}</caption>
        <thead>
          <tr>
            <th scope="col" className="matrix__corner"><span>Reference ↓</span><span>Predicted →</span></th>
            {labels.map((label) => <th key={label} scope="col">{label}</th>)}
            <th scope="col" className="matrix__recall">Recall</th>
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, i) => (
            <tr key={labels[i]}>
              <th scope="row">{labels[i]}</th>
              {row.map((value, j) => {
                const share = rowTotals[i] ? Number(value) / rowTotals[i] : 0;
                const diagonal = i === j;
                return (
                  <td key={labels[j]} className={diagonal ? "is-diagonal" : undefined}
                    style={value ? { background: shade(share), color: ink(share) } : undefined}
                    title={`${labels[i]} predicted as ${labels[j]}: ${value} of ${rowTotals[i]} (${Math.round(share * 100)}%)`}>
                    {value}
                  </td>
                );
              })}
              <td className="matrix__recall num">{rowTotals[i] ? `${Math.round((Number(row[i]) / rowTotals[i]) * 100)}%` : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
