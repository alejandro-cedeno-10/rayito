/**
 * Define `Symbol.asyncDispose` donde falta (Node 20.0–20.3), con el símbolo
 * registrado que buscan los polyfills de `await using`.
 *
 * Lo llama cada módulo que declara una clase con `[Symbol.asyncDispose]`,
 * antes de declararla. Un polyfill en la entrada llega tarde: en ESM los
 * módulos importados se evalúan antes que el cuerpo de la entrada, y el método
 * quedaba con el nombre `"undefined"`.
 */
export function ensureAsyncDispose(): void {
  (Symbol as { asyncDispose?: symbol }).asyncDispose ??= Symbol.for("Symbol.asyncDispose");
}
