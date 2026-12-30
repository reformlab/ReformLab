// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Keeps an error inside a chart: the rest of the page stays, and the chart comes back when something else is drawn. */

import { Component, type ReactNode } from "react";

import { t } from "@/language";

/** `of` says what is drawn, in letters: when it changes, the chart is tried again. */
export class Safe extends Component<{ of: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidUpdate({ of }: { of: string }) {
    if (this.state.failed && of !== this.props.of) this.setState({ failed: false });
  }

  render() {
    return this.state.failed ? <p role="alert" className="text-xs text-red-700">{t.charts.failed}</p> : this.props.children;
  }
}
