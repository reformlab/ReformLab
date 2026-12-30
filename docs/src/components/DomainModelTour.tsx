import { useCallback, useEffect, useRef } from 'react';
import { driver, type DriveStep } from 'driver.js';
import 'driver.js/dist/driver.css';
import styles from './DomainModelTour.module.css';

const tourSteps: DriveStep[] = [
  {
    element: '[aria-label="Population \u2014 click to learn more"]',
    popover: {
      title: 'Population',
      description:
        'One row per household: its income, the energy it burns, and how many real households it stands for. It is one of the two inputs of a simulation.',
      side: 'right',
    },
  },
  {
    element: '[aria-label="Policy \u2014 click to learn more"]',
    popover: {
      title: 'Policy',
      description:
        'What is evaluated: rates by year, energies covered, what is done with the revenue. Several policies can add up.',
      side: 'right',
    },
  },
  {
    element: '[aria-label="Orchestrator \u2014 click to learn more"]',
    popover: {
      title: 'Orchestrator',
      description:
        'It runs the simulation year by year. Each year starts from what the previous one left.',
    },
  },
  {
    element: '[aria-label="Engine \u2014 click to learn more"]',
    popover: {
      title: 'Engine',
      description:
        'It computes the amounts of each household for one year. OpenFisca France by default, and another engine can replace it.',
    },
  },
  {
    element: '[aria-label="Results \u2014 click to learn more"]',
    popover: {
      title: 'Results',
      description:
        'One row per household and per year, with a manifest of everything they depend on.',
    },
  },
  {
    element: '[aria-label="Indicators \u2014 click to learn more"]',
    popover: {
      title: 'Indicators',
      description:
        'What the results say: change in income by tenth of households, budget of the State, and range when an input changes.',
      side: 'left',
    },
  },
];

export default function DomainModelTour() {
  const driverRef = useRef<ReturnType<typeof driver> | null>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    return () => {
      driverRef.current?.destroy();
    };
  }, []);

  const startTour = useCallback(() => {
    driverRef.current?.destroy();
    const driverInstance = driver({
      showProgress: true,
      progressText: 'Step {{current}} of {{total}}',
      showButtons: ['next', 'previous', 'close'],
      allowKeyboardControl: true,
      allowClose: true,
      steps: tourSteps,
      popoverClass: 'reformlab-tour-popover',
      onDestroyed: () => {
        driverRef.current = null;
        buttonRef.current?.focus();
      },
    });
    driverRef.current = driverInstance;
    driverInstance.drive();
  }, []);

  return (
    <button ref={buttonRef} type="button" className={styles.tourButton} onClick={startTour}>
      Take the tour
    </button>
  );
}
