import { useEffect, useState } from "react";
import { api, message, type Preview, type Profile } from "./api";

const PAGE = 100;
const number = new Intl.NumberFormat("fr-FR", { maximumSignificantDigits: 6 });
const show = (value: unknown) =>
  value === null || value === undefined
    ? ""
    : typeof value === "number"
      ? number.format(value)
      : String(value);

export function DataView({ path }: { path: string }) {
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
  }, [path, member]);

  useEffect(() => {
    let current = true;
    api.preview(path, member, offset, PAGE).then(
      (found) => current && setPreview(found),
      () => current && setPreview(null),
    );
    return () => {
      current = false;
    };
  }, [path, member, offset]);

  const openMember = (name: string) => {
    setMember(name);
    setOffset(0);
  };

  return (
    <article className="data-view">
      <div className="toolbar">
        <h1>
          {path}
          {member && ` :: ${member}`}
        </h1>
        {member && <button onClick={() => openMember("")}>Retour à l'archive</button>}
        {profile && profile.kind !== "archive" && (
          <div className="segmented" role="group" aria-label="Affichage">
            <button aria-pressed={tab === "profile"} onClick={() => setTab("profile")}>
              Description
            </button>
            <button aria-pressed={tab === "preview"} onClick={() => setTab("preview")}>
              Contenu
            </button>
          </div>
        )}
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}
      {!profile && !error && <p className="hint">Lecture du fichier…</p>}
      {profile?.kind === "archive" && (
        <ul className="folder-list">
          {profile.members.map((name) => (
            <li key={name}>
              <button onClick={() => openMember(name)}>{name}</button>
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

const UNITS = { table: "ligne", text: "ligne", document: "document", archive: "fichier" };

function Description({ profile }: { profile: Profile }) {
  const rows = profile.rows ?? 0;
  return (
    <>
      <p>
        {number.format(rows)} {UNITS[profile.kind]}
        {rows > 1 && "s"}
        {profile.partial && " analysées, le fichier est plus long"}
        {profile.columns.length > 0 && `, ${profile.columns.length} champs`}
      </p>
      {profile.columns.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Champ</th>
                <th>Type</th>
                <th className="num">Manquants</th>
                <th className="num">Distincts</th>
                <th className="num">Minimum</th>
                <th className="num">Moyenne</th>
                <th className="num">Maximum</th>
              </tr>
            </thead>
            <tbody>
              {profile.columns.map((column) => (
                <tr key={column.name}>
                  <th scope="row">{column.name}</th>
                  <td>{column.type.toLowerCase()}</td>
                  <td className="num">{column.missing > 0 && `${show(column.missing)} %`}</td>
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
            Formes de lignes les plus fréquentes (a remplace un mot, 9 un nombre). C'est ce que voit
            l'agent en mode protégé.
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
        <button disabled={offset === 0} onClick={() => onPage(Math.max(0, offset - PAGE))}>
          Précédentes
        </button>
        <span>
          Lignes {number.format(offset + 1)} à {number.format(offset + preview.rows.length)}
        </span>
        <button
          disabled={offset + preview.rows.length >= rows}
          onClick={() => onPage(offset + PAGE)}
        >
          Suivantes
        </button>
      </div>
    </>
  );
}
