/**
 * Commands that people copy to connect something to this Adriano.
 */
import { apiBaseUrl } from "@/config";
import type { ManagedSourceOut } from "@/types/sources";

const RUNNER_IMAGE = "ghcr.io/exhuma/purveyor-runner:0.4.0";

/** Address of the server as others reach it. */
function serverUrl(): string {
  return new URL(apiBaseUrl || "/", window.location.origin).href.replace(
    /\/$/,
    "",
  );
}

/**
 * The command that starts a runner in a container. Without the file
 * `runner.toml` beside it, a runner would read nothing.
 *
 * :param token: The token of the runner.
 * :returns: A command for a shell.
 */
export function runnerCommand(token: string): string {
  return [
    "docker run --detach --restart unless-stopped --name adriano-runner",
    `--env PURVEYOR_RUNNER_SERVER=${serverUrl()}/api/runner`,
    `--env PURVEYOR_RUNNER_TOKEN=${token}`,
    "--volume ./runner.toml:/etc/purveyor/runner.toml:ro",
    `${RUNNER_IMAGE} --config /etc/purveyor/runner.toml`,
  ].join(" \\\n  ");
}

/** Quote a text that people chose, so that a shell takes it literally. */
function quoted(text: string): string {
  return `'${text.replaceAll("'", "'\\''")}'`;
}

/** The project of a push, as the records of the source name it, ready
 *  for the shell. */
function projectOf(source: ManagedSourceOut): string {
  const { url, folder } = source.settings as { url?: string; folder?: string };
  switch (source.adapter) {
    case "git":
      // Not URL.pathname, which would encode a space or an umlaut.
      return quoted(
        url!
          .replace(/^[^:]+:\/\/[^/]*/, "")
          .replace(/^\/+|\/+$/g, "")
          .replace(/\.git$/, ""),
      );
    case "folder":
      return quoted(folder!);
    default:
      return '"$CI_PROJECT_PATH"';
  }
}

/**
 * The script with which a CI job pushes a candidate. It contains no
 * token.
 *
 * :param source: The source that the push belongs to.
 * :returns: Lines for a shell with curl, git and jq.
 */
export function pushCommand(source: ManagedSourceOut): string {
  return `file=doc/decisions/2026-01-05-use-redis.md
ref=\${CI_COMMIT_REF_NAME:-$(git branch --show-current)}
jq --null-input --rawfile content "$file" \\
  --arg project ${projectOf(source)} \\
  --arg uuid "$(sed -n 's/^uuid: *//p' "$file" | tr -d "\\"'" | head -n 1)" \\
  --arg ref "$ref" --arg path "$file" \\
  --arg author "$(git log -1 --format=%ae -- "$file")" \\
  '{project: $project, adr_uuid: $uuid, ref: $ref, path: $path,
    content: $content, author: $author}' |
curl --fail-with-body --request PUT \\
  --header "Authorization: Bearer $ADRIANO_PUSH_TOKEN" \\
  --header "Content-Type: application/json" \\
  --data-binary @- ${serverUrl()}/api/v1/candidates`;
}
