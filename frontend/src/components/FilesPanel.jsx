import { useCallback, useEffect, useState } from "react";
import api, { errorText } from "../api/client";
import { fmtSize } from "../utils";
import { Alert } from "./common";

export async function downloadFile(f) {
  const r = await api.get(`/files/${f.id}`, { responseType: "blob" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(r.data);
  a.download = f.filename;
  a.click();
}

export default function FilesPanel({ tender }) {
  const [files, setFiles] = useState([]);
  const [error, setError] = useState("");
  const editable = tender.can_edit && ["draft", "published"].includes(tender.status);

  const load = useCallback(() => {
    api.get(`/tenders/${tender.id}/files`).then((r) => setFiles(r.data));
  }, [tender.id]);
  useEffect(load, [load]);

  const upload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    try {
      await api.post(`/tenders/${tender.id}/files`, body);
      setError("");
      load();
    } catch (err) {
      setError(errorText(err));
    }
    e.target.value = "";
  };

  const remove = async (f) => {
    if (!window.confirm(`Удалить файл «${f.filename}»?`)) return;
    await api.delete(`/files/${f.id}`);
    load();
  };

  return (
    <section className="card">
      <h2>Документация</h2>
      <Alert error={error} />
      <ul className="files">
        {files.map((f) => (
          <li key={f.id}>
            <a href="#" onClick={(e) => { e.preventDefault(); downloadFile(f); }}>{f.filename}</a>
            <small className="muted"> {fmtSize(f.size)}</small>
            {editable && <button className="link-btn" onClick={() => remove(f)}>удалить</button>}
          </li>
        ))}
        {files.length === 0 && <li className="muted">Файлы не загружены</li>}
      </ul>
      {editable && (
        <label className="btn ghost">Загрузить файл<input type="file" hidden onChange={upload} /></label>
      )}
    </section>
  );
}
