import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Copy, MonitorPlay, Pencil, Plus, Trash2 } from "lucide-react";
import { Alert, ConfirmDialog, EmptyState, Modal, PageHeader, PageLoader, Spinner, Switch, usePolling, useToast } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { formatRelative } from "../lib/format";
import type { Camera, Display } from "../types";
import { t } from "../lib/i18n";

/** Jeden řetězec pro CARACAL: adresa Elenvaru a token obrazovky. */
function connectionCode(address: string, token: string): string {
  const json = JSON.stringify({ u: address.trim().replace(/\/+$/, ""), t: token });
  return "elenvar1." + window.btoa(json).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function CameraPicker({ cameras, value, onChange }: { cameras: Camera[]; value: number[] | null; onChange: (ids: number[] | null) => void }) {
  const groups = useMemo(() => {
    const map = new Map<string, Camera[]>();
    for (const c of cameras) map.set(c.nvr_name, [...(map.get(c.nvr_name) ?? []), c]);
    return [...map.entries()];
  }, [cameras]);
  const toggle = (id: number) => onChange((value ?? []).includes(id) ? (value ?? []).filter((x) => x !== id) : [...(value ?? []), id]);
  return (
    <div className="field">
      <Switch checked={value === null} onChange={(v) => onChange(v ? null : [])} label={t("Všechny kamery")} description={t("Včetně kamer, které přibudou později.")} />
      {value !== null &&
        groups.map(([nvr, list]) => (
          <fieldset key={nvr} className="camera-pick">
            <legend>{nvr}</legend>
            {list.map((c) => (
              <label key={c.id}>
                <input type="checkbox" checked={value.includes(c.id)} onChange={() => toggle(c.id)} /> {c.name}
              </label>
            ))}
          </fieldset>
        ))}
    </div>
  );
}

function DisplayModal({ display, cameras, onClose, onSaved }: { display?: Display; cameras: Camera[]; onClose: () => void; onSaved: (created?: Display) => void }) {
  const [name, setName] = useState(display?.name ?? "");
  const [ids, setIds] = useState<number[] | null>(display ? display.camera_ids : []);
  const [enabled, setEnabled] = useState(display?.enabled ?? true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (ids !== null && ids.length === 0) {
      setError(t("Vyberte aspoň jednu kameru."));
      return;
    }
    setBusy(true);
    try {
      const saved = await api<Display>(display ? `/api/displays/${display.id}` : "/api/displays", {
        method: display ? "PATCH" : "POST",
        body: display ? { name, camera_ids: ids, enabled } : { name, camera_ids: ids },
      });
      onSaved(display ? undefined : saved);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Modal
      title={display ? t("Upravit obrazovku") : t("Přidat obrazovku")}
      onClose={onClose}
      footer={
        <>
          <span className="toolbar-spacer" />
          <button type="button" className="btn btn-ghost" onClick={onClose}>{t("Zrušit")}</button>
          <button type="submit" form="display-form" className="btn btn-primary" disabled={busy}>
            {busy ? <Spinner size={16} /> : null} {t("Uložit")}
          </button>
        </>
      }
    >
      <form id="display-form" className="form" onSubmit={submit}>
        <div className="field">
          <label htmlFor="d-name">{t("Název")}</label>
          <input id="d-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required maxLength={128} placeholder={t("např. Televize na vrátnici")} />
        </div>
        <CameraPicker cameras={cameras} value={ids} onChange={setIds} />
        {display && <Switch checked={enabled} onChange={setEnabled} label={t("Přístup povolen")} description={t("Vypnutím obraz na obrazovce do několika sekund skončí.")} />}
        {error && <Alert>{error}</Alert>}
      </form>
    </Modal>
  );
}

function CodeModal({ display, onClose }: { display: Display; onClose: () => void }) {
  const toast = useToast();
  const [address, setAddress] = useState(window.location.origin);
  const code = connectionCode(address, display.token ?? "");
  const copy = async () => {
    try {
      await window.navigator.clipboard.writeText(code);
      toast(t("Kód byl zkopírován."));
    } catch {
      toast(t("Kód označte a zkopírujte ručně."), "error");
    }
  };
  return (
    <Modal
      title={t("Kód pro obrazovku {name}", { name: display.name })}
      onClose={onClose}
      footer={
        <>
          <span className="toolbar-spacer" />
          <button type="button" className="btn btn-primary" onClick={onClose}>{t("Hotovo")}</button>
        </>
      }
    >
      <div className="form">
        <Alert kind="warning">{t("Zkopírujte si kód teď, znovu se neukáže. Kdo ho má, vidí živý obraz vybraných kamer.")}</Alert>
        <div className="field">
          <label htmlFor="d-code">{t("Připojovací kód")}</label>
          <textarea id="d-code" className="input mono" rows={4} readOnly value={code} onFocus={(e) => e.target.select()} />
        </div>
        <button type="button" className="btn btn-ghost" onClick={() => void copy()}>
          <Copy size={16} /> {t("Kopírovat")}
        </button>
        <p className="muted small">{t("V CARACAL: Playlist → Přidat → Kamery z Elenvaru. V CARACAL Fleet: Přidat → Kamera → Kamery z Elenvaru.")}</p>
        <div className="field">
          <label htmlFor="d-addr">{t("Adresa Elenvaru, jak ji vidí obrazovka")}</label>
          <input id="d-addr" className="input" type="url" value={address} onChange={(e) => setAddress(e.target.value)} spellCheck={false} />
        </div>
      </div>
    </Modal>
  );
}

export function DisplaysPage() {
  const toast = useToast();
  const [displays, setDisplays] = useState<Display[] | null>(null);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Display | "new" | null>(null);
  const [created, setCreated] = useState<Display | null>(null);
  const [deleting, setDeleting] = useState<Display | null>(null);

  const load = useCallback(async () => {
    try {
      setDisplays(await api<Display[]>("/api/displays"));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
    api<Camera[]>("/api/cameras").then(setCameras).catch((err) => setError(errorMessage(err)));
  }, [load]);
  usePolling(() => void load(), 10000);

  if (!displays) return error ? <Alert>{error}</Alert> : <PageLoader />;
  const names = (d: Display) =>
    d.camera_ids === null ? t("Všechny kamery") : cameras.filter((c) => d.camera_ids!.includes(c.id)).map((c) => c.name).join(", ") || "—";

  return (
    <div className="page">
      <PageHeader
        title={t("Obrazovky")}
        subtitle={t("Živý obraz vybraných kamer na televizích s CARACAL, bez hesla k NVR")}
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setEditing("new")}>
            <Plus size={16} /> {t("Přidat obrazovku")}
          </button>
        }
      />
      {error && <Alert>{error}</Alert>}
      {displays.length === 0 ? (
        <EmptyState icon={<MonitorPlay size={28} />} title={t("Zatím žádné obrazovky")}>
          {t("Vyberte kamery, zkopírujte kód a vložte ho do CARACAL. Televize dostane jen živý obraz těchto kamer a přístup jde kdykoli zrušit.")}
        </EmptyState>
      ) : (
        <div className="panel">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{t("Název")}</th>
                  <th>{t("Kamery")}</th>
                  <th>{t("Naposledy")}</th>
                  <th>{t("Právě přehrává")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {displays.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <strong>{d.name}</strong>
                      {!d.enabled && <div className="muted small">{t("Přístup vypnutý")}</div>}
                    </td>
                    <td>{names(d)}</td>
                    <td className="nowrap">
                      {formatRelative(d.last_used_at)}
                      {d.last_ip && <div className="muted small mono">{d.last_ip}</div>}
                    </td>
                    <td>{d.streams || "—"}</td>
                    <td className="nowrap">
                      <button type="button" className="icon-btn" onClick={() => setEditing(d)} title={t("Upravit")} aria-label={t("Upravit")}><Pencil size={16} /></button>
                      <button type="button" className="icon-btn" onClick={() => setDeleting(d)} title={t("Smazat")} aria-label={t("Smazat")}><Trash2 size={16} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {editing && (
        <DisplayModal
          display={editing === "new" ? undefined : editing}
          cameras={cameras}
          onClose={() => setEditing(null)}
          onSaved={(d) => {
            setEditing(null);
            if (d) setCreated(d);
            void load();
          }}
        />
      )}
      {created && <CodeModal display={created} onClose={() => setCreated(null)} />}
      {deleting && (
        <ConfirmDialog
          title={t("Smazat obrazovku {name}?", { name: deleting.name })}
          message={t("Obraz kamer na ní do několika sekund skončí.")}
          confirmLabel={t("Smazat")}
          danger
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            try {
              await api(`/api/displays/${deleting.id}`, { method: "DELETE" });
              toast(t("Obrazovka byla smazána, její kód už neplatí."));
              setDeleting(null);
              void load();
            } catch (err) {
              toast(errorMessage(err), "error");
            }
          }}
        />
      )}
    </div>
  );
}
