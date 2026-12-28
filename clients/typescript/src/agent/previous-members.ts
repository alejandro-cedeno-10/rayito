/**
 * Los VMs que un despliegue anterior del mismo agente dejó vivos (una imagen,
 * una flota: la flota nueva los adoptaría al volver a listar). Puro: la flota
 * lista y termina; este módulo decide qué es un VM anterior y qué pasos se
 * emiten con `replacePrevious` o sin él. Espejo de
 * `rayito._agent._previous_members`.
 */

import type { AgentDeployStep } from "./deploy-plan.js";
import type { MemberListing } from "./fleet-base.js";

export const STEP_PREVIOUS_MEMBERS_ALIVE = "previous_members_alive";
export const STEP_PREVIOUS_MEMBERS_REPLACED = "previous_members_replaced";
export const STEP_PREVIOUS_MEMBER_UNPROVEN = "previous_member_unproven";
export const STEP_PREVIOUS_MEMBER_NOT_TERMINATED = "previous_member_not_terminated";
export const STEP_PREVIOUS_LISTING_FAILED = "previous_listing_failed";
/** Los pasos que son avisos (la CLI los añade a `warnings` en `--json`). */
export const PREVIOUS_WARNING_STEPS: ReadonlySet<string> = new Set([
  STEP_PREVIOUS_MEMBERS_ALIVE,
  STEP_PREVIOUS_MEMBER_UNPROVEN,
  STEP_PREVIOUS_MEMBER_NOT_TERMINATED,
  STEP_PREVIOUS_LISTING_FAILED,
]);

/** Lo que el listado vio antes de arrancar la flota nueva, o la clase del error
 * si no se pudo listar. */
export interface PreviousMembers {
  readonly members: readonly MemberListing[];
  readonly failure?: string | undefined;
}

/** Lo que pasó al intentar terminar un VM anterior: si se terminó, o el error. */
export interface TerminationOutcome {
  readonly member: MemberListing;
  readonly terminated: boolean;
  readonly failed: boolean;
}

/** Los anteriores que la flota nueva no usa: una plaza aparcada que su pool
 * recuperó del despliegue anterior ya es suya. */
export function membersOutside(
  previous: PreviousMembers,
  claimed: ReadonlySet<string>,
): readonly MemberListing[] {
  return previous.members.filter((item) => !claimed.has(item.sandboxId));
}

/** El paso sin reemplazo: el listado que falló o cuántos VMs siguen vivos. */
export function unreplacedSteps(
  previous: PreviousMembers,
  members: readonly MemberListing[],
): AgentDeployStep[] {
  if (previous.failure !== undefined) {
    return [{ kind: STEP_PREVIOUS_LISTING_FAILED, detail: previous.failure }];
  }
  return members.length === 0
    ? []
    : [{ kind: STEP_PREVIOUS_MEMBERS_ALIVE, detail: String(members.length) }];
}

/** Un aviso por cada VM que sigue vivo (sin probar o que falló al terminarlo)
 * y, al final, cuántos se terminaron. */
export function replacementSteps(outcomes: readonly TerminationOutcome[]): AgentDeployStep[] {
  const warnings = outcomes.flatMap(({ member, failed }): AgentDeployStep[] => {
    if (member.proven === false) {
      return [{ kind: STEP_PREVIOUS_MEMBER_UNPROVEN, detail: member.sandboxId }];
    }
    return failed ? [{ kind: STEP_PREVIOUS_MEMBER_NOT_TERMINATED, detail: member.sandboxId }] : [];
  });
  const terminated = outcomes.filter((outcome) => outcome.terminated).length;
  return [...warnings, { kind: STEP_PREVIOUS_MEMBERS_REPLACED, detail: String(terminated) }];
}
