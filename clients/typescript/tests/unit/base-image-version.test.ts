/**
 * La plataforma devuelve `baseImageVersion` como `mayor.menor` (`4.3`) y
 * `create`/`update-microvm-image` sólo aceptan la mayor. Espejo de
 * `test_base_image_version.py` sobre los mismos vectores.
 */

import { readFileSync } from "node:fs";
import { afterEach, describe, expect, test } from "vitest";
import {
  baseImageVersionMatches,
  configurationMatches,
  requestableBaseImageVersion,
} from "../../src/images/gateway.js";
import { desiredConfiguration } from "../../src/images/publish-domain.js";
import {
  _resetBuildClientsFactory,
  _setBuildClientsFactory,
  buildInBackground,
} from "../../src/templates/build.js";
import { Template } from "../../src/templates/dsl.js";
import { FakeBuildClients, makeBaseZip } from "./m15-fake-build-clients.js";

const VECTORS = JSON.parse(
  readFileSync(
    new URL("../../../../testdata/images/base-version-vectors.json", import.meta.url),
    "utf8",
  ),
) as {
  requestable: Array<{ echoed: string; requested: string }>;
  matches: Array<{ echoed: string | null; desired: string; matches: boolean }>;
};

const BASE_ARN = "arn:aws:lambda:us-east-1:123456789012:microvm-image:rayito-base";
const BUCKET = "my-artifact-bucket";
const SUBMIT_CALLS = new Set(["createMicrovmImage", "updateMicrovmImage"]);

function clientsWithBaseImage(): FakeBuildClients {
  const clients = new FakeBuildClients();
  clients.images.set(BASE_ARN, { state: "CREATED" });
  clients.versions.set(`${BASE_ARN}#1`, {
    state: "SUCCESSFUL",
    status: "ACTIVE",
    imageVersion: "1",
    createdAt: new Date(1).toISOString(),
    baseImageArn: "arn:aws:lambda:us-east-1:aws:microvm-image:al2023-1",
    baseImageVersion: "4.3",
    buildRoleArn: "arn:aws:iam::123456789012:role/rayito-build",
    codeArtifact: { uri: `s3://${BUCKET}/base.zip` },
  });
  clients.objects.set(
    `${BUCKET}/base.zip`,
    makeBaseZip('FROM scratch\nCMD ["/usr/local/bin/rayd"]\n'),
  );
  return clients;
}

function echoBaseVersion(clients: FakeBuildClients, key: string, baseImageVersion: string): void {
  const version = clients.versions.get(key);
  if (version === undefined) {
    throw new Error(`versión no sembrada: ${key}`);
  }
  clients.versions.set(key, { ...version, baseImageVersion });
}

afterEach(() => {
  _resetBuildClientsFactory();
});

describe("baseImageVersion con versión menor", () => {
  test.each(VECTORS.requestable)("requestable($echoed) es $requested", ({ echoed, requested }) => {
    expect(requestableBaseImageVersion(echoed)).toBe(requested);
  });

  test.each(VECTORS.matches)(
    "matches($echoed, $desired) es $matches",
    ({ echoed, desired, matches }) => {
      expect(baseImageVersionMatches(echoed, desired)).toBe(matches);
    },
  );

  test.each(["4.3", "4", "4.0"])("la publicación de %s pide solo la mayor", (version) => {
    const desired = desiredConfiguration({
      settings: {
        imageName: "rayito-base",
        baseImageVersion: version,
        memoryMib: 2048,
        osCapabilities: undefined,
        environmentVariables: {},
      },
      region: "us-east-1",
      buildRoleArn: "arn:aws:iam::123456789012:role/rayito-build",
      artifactUri: "s3://b/k.zip",
    });
    expect(desired["baseImageVersion"]).toBe("4");
  });

  test("una versión listada con menor se reutiliza al publicar su mayor", () => {
    const desired = { baseImageVersion: "4", codeArtifact: { uri: "s3://b/k.zip" } };
    expect(configurationMatches({ ...desired, baseImageVersion: "4.3" }, desired)).toBe(true);
    expect(configurationMatches({ ...desired, baseImageVersion: "3.4" }, desired)).toBe(false);
  });

  test.each([
    ["4.3", 0],
    ["4.4", 0],
    ["5.0", 1],
  ])(
    "un template sobre una base %s reconstruye solo con una mayor nueva",
    async (rebuiltBase, submits) => {
      const clients = clientsWithBaseImage();
      _setBuildClientsFactory(() => clients);
      const template = new Template().fromBaseImage();
      const options = { bucket: BUCKET, contextDir: "." };
      const handle = await buildInBackground(template, "mi-template", options);
      const built = `${handle.arn}#${handle.version}`;
      expect(clients.versions.get(built)?.["baseImageVersion"]).toBe("4");
      echoBaseVersion(clients, built, "4.3");
      echoBaseVersion(clients, `${BASE_ARN}#1`, rebuiltBase);
      clients.calls.length = 0;

      await buildInBackground(template, "mi-template", options);

      expect(clients.calls.filter(([call]) => SUBMIT_CALLS.has(call))).toHaveLength(submits);
    },
  );
});
