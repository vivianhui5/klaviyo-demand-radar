import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Tabs } from "./Tabs";

describe("Tabs", () => {
  it("marks the current tab, reports clicks and draws a divider where asked", () => {
    const onChange = vi.fn();
    const { container } = render(
      <Tabs
        label="Actions"
        value="slow"
        onChange={onChange}
        options={[
          { id: "slow", label: "Slow down", count: 3 },
          { id: "done", label: "Done", count: 1, divider: true },
        ]}
      />,
    );
    expect(screen.getByRole("button", { name: /Slow down/ })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: /Done/ }));
    expect(onChange).toHaveBeenCalledWith("done");
    expect(container.querySelectorAll(".tab-divider")).toHaveLength(1);
  });
});
