import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AuthPage } from "@/pages/AuthPage";

describe("AuthPage", () => {
  it("switches between Sign In and Register modes", () => {
    render(<AuthPage onAuthenticated={vi.fn()} />);

    expect(
      screen.getAllByRole("button", { name: /^Sign In$/ })
    ).toHaveLength(2);
    expect(screen.queryByLabelText("Full Name")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Register" }));
    expect(screen.getByLabelText("Full Name")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Create Account" })
    ).toBeInTheDocument();
  });
});
