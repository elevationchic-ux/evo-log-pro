'use client';

import RegistreGenerique from '@/components/registre-generique/RegistreGenerique';
import { registreCargoHandlingPlan } from '@/components/port-operations/registres';

const configCargoHandlingPlan = {
  ...registreCargoHandlingPlan,
  permModule: 'port',
};

export default function PortOperationsQuaiPage() {
  return (
    <RegistreGenerique
      config={configCargoHandlingPlan}
    />
  );
}
