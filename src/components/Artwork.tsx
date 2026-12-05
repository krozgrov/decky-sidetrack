import { CSSProperties } from "react";

export function Artwork({ src, size = 48, style }: { src?: string; size?: number; style?: CSSProperties }) {
  return (
    <div
      style={{
        width: size,
        height: size,
        minWidth: size,
        borderRadius: 6,
        backgroundColor: "#2a2d34",
        backgroundImage: src ? `url("${src}")` : undefined,
        backgroundSize: "cover",
        backgroundPosition: "center",
        ...style,
      }}
    />
  );
}

export function TwoLine({ title, subtitle }: { title: string; subtitle?: string }) {
  const clip: CSSProperties = { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };
  return (
    <div style={{ display: "flex", flexDirection: "column", minWidth: 0, flex: 1, textAlign: "left" }}>
      <div style={{ ...clip, fontSize: 14 }}>{title}</div>
      {subtitle ? <div style={{ ...clip, fontSize: 12, opacity: 0.65 }}>{subtitle}</div> : null}
    </div>
  );
}
