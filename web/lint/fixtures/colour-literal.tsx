const cn = (...classes: string[]) => classes.join(" ");
const accent = "#c14800";
export const theme = { borderColor: "#ff8800" };
export const rgb = "rgb(10, 20, 30)";
export const hsl = "hsl(20 50% 50%)";
export const oklch = "oklch(0.5 0.1 40)";
export const Inline = () => <div style={{ color: "#fff" }}>x</div>;
export const Template = () => (
  <div style={{ border: `1px solid ${accent} #333` }}>x</div>
);
export const Class = () => <div className={cn("p-4", "#abc")}>x</div>;
