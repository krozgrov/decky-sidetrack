import { DialogButton } from "@decky/ui";
import { ReactNode } from "react";
import { Artwork, TwoLine } from "./Artwork";

interface Props {
  artwork?: string;
  title: string;
  subtitle?: string;
  right?: ReactNode;
  onClick: () => void;
}

/** A focusable, controller-friendly row with artwork and two lines of text. */
export function ListRow({ artwork, title, subtitle, right, onClick }: Props) {
  return (
    <DialogButton
      onClick={onClick}
      style={{
        display: "flex",
        alignItems: "center",
        gap: 10,
        padding: "6px 8px",
        minWidth: 0,
        width: "100%",
        marginBottom: 4,
      }}
    >
      <Artwork src={artwork} size={40} />
      <TwoLine title={title} subtitle={subtitle} />
      {right}
    </DialogButton>
  );
}
