// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";

// Some screens take almost a second to load on an idle machine, and the default wait is one second.
configure({ asyncUtilTimeout: 5000 });

// Polyfill ResizeObserver for Radix UI components
global.ResizeObserver = class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// jsdom does not scroll
Element.prototype.scrollIntoView = () => undefined;
