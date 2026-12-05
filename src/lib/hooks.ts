import { useEffect, useState } from "react";
import { player, PlayerState } from "./player";

export function usePlayer(): PlayerState {
  const [state, setState] = useState<PlayerState>(player.state);
  useEffect(() => player.subscribe(setState), []);
  return state;
}
