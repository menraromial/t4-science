import { ArrowLeft, MessageSquarePlus } from "lucide-react";
import { useEffect, useState } from "react";
import { message, type Preview, type Profile, type ProjectApi } from "./api";
import { count, formatNumber, t, withUnit, type TextKey } from "./i18n";
import { IconButton, Segmented } from "./ui";

const PAGE = 100;
const show = (value: unknown) =>
  value === null || value === undefined
    ? ""
    : typeof value === "number"
      ? formatNumber(value)
      : String(value);

interface Props {
  api: ProjectApi;
  path: string;
  onBack: () => void;
  onAsk: (text: string) => void;
}

export function DataView({ api, path, onBack, onAsk }: Props) {
  const [member, setMember] = useState("");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [offset, setOffset] = useState(0);
  const [tab, setTab] = useState<"profile" | "preview">("profile");
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    setProfile(null);
    setError("");
    api.profile(path, member).then(
      (found) => current && setProfile(found),
      (e) => current && setError(message(e)),
    );
    return () => {
      current = false;
    };
  }, [api, path, member]);

  useEffect(() => {
    let current = true;
    api.preview(path, member, offset, PAGE).then(
      (found) => current && setPreview(found),
      () => current && setPreview(null),
    );
    return () => {
      current = false;
    };
  }, [api, path, member, offset]);

  const openMember = (name: string) => {
    setMember(name);
    setOffset(0);
  };

  return (
    <article className="data-view">
      <div className="toolbar">
        <IconButton
          icon={ArrowLeft}
          label={member ? t("Back to the archive") : t("Back to the files")}
          onClick={() => (member ? openMember("") : onBack())}
        />
        <h2 title={path}>
          {path}
          {member && ` :: ${member}`}
        </h2>
        {profile && profile.kind !== "archive" && (
          <Segmented
            label={t("View")}
            value={tab}
            options={[
              { value: "profile", label: t("Description") },
              { value: "preview", label: t("Content") },
            ]}
            onChange={setTab}
          />
        )}
        <IconButton
          icon={MessageSquarePlus}
          label={t("Ask about this file")}
          onClick={() => onAsk(t("Describe the file {path} and suggest useful figures.", { path }))}
        />
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}
      {!profile && !error && <div className="skeleton tall" role="status" aria-label={t("Reading the file…")} />}
      {profile?.kind === "archive" && (
        <ul className="members">
          {profile.members.map((name) => (
            <li key={name}>
              <button type="button" className="row" onClick={() => openMember(name)}>{name}</button>
            </li>
          ))}
        </ul>
      )}
      {profile && profile.kind !== "archive" && tab === "profile" && (
        <Description profile={profile} />
      )}
      {profile && profile.kind !== "archive" && tab === "preview" && preview && (
        <Content preview={preview} offset={offset} rows={profile.rows ?? 0} onPage={setOffset} />
      )}
    </article>
  );
}

const UNITS: Record<Profile["kind"], [TextKey, TextKey]> = {
  table: ["{n} row", "{n} rows"],
  text: ["{n} line", "{n} lines"],
  document: ["{n} document", "{n} documents"],
  archive: ["{n} file", "{n} files"],
};

function Description({ profile }: { profile: Profile }) {
  const rows = profile.rows ?? 0;
  return (
    <>
      <p>
        {[
          count(rows, ...UNITS[profile.kind]),
          profile.columns.length > 0 && count(profile.columns.length, "{n} field", "{n} fields"),
          profile.partial && t("only the beginning of the file was analysed"),
        ]
          .filter(Boolean)
          .join(", ")}
      </p>
      {profile.columns.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{t("Field")}</th>
                <th>{t("Type")}</th>
                <th className="num">{t("Missing")}</th>
                <th className="num">{t("Distinct")}</th>
                <th className="num">{t("Minimum")}</th>
                <th className="num">{t("Mean")}</th>
                <th className="num">{t("Maximum")}</th>
              </tr>
            </thead>
            <tbody>
              {profile.columns.map((column) => (
                <tr key={column.name}>
                  <th scope="row">{column.name}</th>
                  <td>{column.type.toLowerCase()}</td>
                  <td className="num">{column.missing > 0 && show(column.missing) + withUnit("%")}</td>
                  <td className="num">{show(column.distinct)}</td>
                  <td className="num">{show(column.min)}</td>
                  <td className="num">{show(column.mean)}</td>
                  <td className="num">{show(column.max)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {profile.shapes.length > 0 && (
        <>
          <p className="hint">
            {t("Most frequent shapes of lines (a stands for a word, 9 for a number). This is what the agent sees in protected mode.")}
          </p>
          <pre>{profile.shapes.join("\n")}</pre>
        </>
      )}
    </>
  );
}

interface ContentProps {
  preview: Preview;
  offset: number;
  rows: number;
  onPage: (offset: number) => void;
}

function Content({ preview, offset, rows, onPage }: ContentProps) {
  if (preview.kind !== "table") return <pre>{preview.text}</pre>;
  return (
    <>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              {preview.columns.map((name, j) => (
                <th key={name} className={typeof preview.rows[0]?.[j] === "number" ? "num" : undefined}>
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {preview.rows.map((row, i) => (
              <tr key={offset + i}>
                {row.map((value, j) => (
                  <td key={j} className={typeof value === "number" ? "num" : undefined}>
                    {show(value)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="pager">
        <button type="button" className="button small" disabled={offset === 0} onClick={() => onPage(Math.max(0, offset - PAGE))}>
          {t("Previous rows")}
        </button>
        <span>
          {t("Rows {first} to {last}", {
            first: formatNumber(offset + 1),
            last: formatNumber(offset + preview.rows.length),
          })}
        </span>
        <button
          type="button"
          className="button small"
          disabled={offset + preview.rows.length >= rows}
          onClick={() => onPage(offset + PAGE)}
        >
          {t("Next rows")}
        </button>
      </div>
    </>
  );
}
