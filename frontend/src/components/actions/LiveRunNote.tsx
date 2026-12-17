import { Link } from "react-router-dom";

/** Explains why only previews are offered when no Klaviyo account is connected. */
export function LiveRunNote() {
  return (
    <p className="subtle">
      Previews only: connect a Klaviyo account to run actions for real. A preview shows exactly
      what would change and is logged, but nothing is sent. <Link to="/connect">How connecting works</Link>
    </p>
  );
}
