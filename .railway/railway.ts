import { defineRailway, github, project, service } from "railway/iac";

// Railway stops reading railway.toml/json on 2027-01-01; `railway config apply`
// stores these settings on the service instead. Deploys do not read this file.
export const partial = "yt-automate";

export default defineRailway((ctx) => {
  const app = service("yt-automate", {
    source: github("roycvn/yt-automate", { branch: "main", checkSuites: false }),
    build: { builder: "DOCKERFILE", dockerfilePath: "Dockerfile", buildEnvironment: "V3" },
    start: "sh -c 'uvicorn src.web.app:app --host 0.0.0.0 --port ${PORT:-8080}'",
    healthcheck: "/",
    healthcheckTimeout: 300,
    deploy: { restartPolicyType: "ON_FAILURE", restartPolicyMaxRetries: 3 },
    replicas: { "asia-southeast1-eqsg3a": 1 },
  });

  return project(ctx.projectName, {
    // Variables stay in Railway: never read or written from here.
    variables: { managed: false },
    resources: [app],
  });
});
