// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Keeps an error inside a part of the page: the rest stays, and the part comes back when it has something else to show. */

import { Component, type ReactNode } from "react";

import { t } from "@/language";

/** `of` says what is shown, in letters: when it changes, the part is tried again. */
export class Safe extends Component<{ of: string; chart?: boolean; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidUpdate({ of }: { of: string }) {
    if (this.state.failed && of !== this.props.of) this.setState({ failed: false });
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return <p role="alert" className="text-xs text-red-700">{this.props.chart ? t.charts.failed : t.partFailed}</p>;
  }
}
