import { Status } from "../api";

export default function Evaluate({ status }: { status: Status | null }) {
  return <><h1>Evaluate</h1><p className="lede">Built in a later milestone. {status ? "" : ""}</p></>;
}
