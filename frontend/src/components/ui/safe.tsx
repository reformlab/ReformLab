// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Keeps an error inside a part of the page: the rest stays, and the part is tried again each time it has something to show. */

import { Component, type ReactNode } from "react";

import { t } from "@/language";

interface SafeProps { chart?: boolean; children: ReactNode }

export class Safe extends Component<SafeProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidUpdate({ children }: SafeProps) {
    // React makes `children` again each time that the page around it changes, and only then
    if (this.state.failed && children !== this.props.children) this.setState({ failed: false });
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return <p role="alert" className="text-xs text-red-700">{this.props.chart ? t.charts.failed : t.partFailed}</p>;
  }
}
