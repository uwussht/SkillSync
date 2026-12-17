/** Screen 6 - Teachers: database, recommendations, assignment. */
import { useState } from "react";

import { api, type Lang, type Level, type Syllabus, type Teacher, type TeacherRecommendation } from "../api";
import type { ScreenProps } from "../App";
import { useI18n } from "../i18n";
import { Async, Badge, Card, ErrorBox, SampleTag, useAsync } from "../ui";

const LEVELS: Level[] = ["Beginner", "Middle", "Senior"];
const LANGS: Lang[] = ["kk", "ru", "en"];

const BLANK = {
  name: "",
  skills: "",
  skill_level: "Middle" as Level,
  languages: ["ru"] as Lang[],
  max_hours: 600,
  assigned_hours: 0,
  note: "",
};

export default function TeachersScreen({ syllabusId }: ScreenProps) {
  const { t } = useI18n();
  const [error, setError] = useState<unknown>(null);
  const [form, setForm] = useState({ ...BLANK });
  const [editingId, setEditingId] = useState<number | null>(null);
  const [moduleId, setModuleId] = useState<number | null>(null);
  const [teachLang, setTeachLang] = useState<Lang>("ru");
  const [rec, setRec] = useState<TeacherRecommendation | null>(null);
  const [assignHours, setAssignHours] = useState<Record<number, number>>({});

  const teachers = useAsync<Teacher[]>(() => api.get<Teacher[]>("/teachers"), []);
  const syllabus = useAsync<Syllabus | null>(
    () => (syllabusId ? api.get<Syllabus>(`/syllabi/${syllabusId}`) : Promise.resolve(null)),
    [syllabusId],
  );

  const save = async () => {
    setError(null);
    const body = {
      name: form.name,
      skills: form.skills.split(",").map((s) => s.trim()).filter(Boolean),
      skill_level: form.skill_level,
      languages: form.languages,
      max_hours: Number(form.max_hours),
      assigned_hours: Number(form.assigned_hours),
      note: form.note || null,
    };
    try {
      if (editingId) await api.patch(`/teachers/${editingId}`, body).catch(() => api.post(`/teachers`, body));
      else await api.post("/teachers", body);
      setForm({ ...BLANK });
      setEditingId(null);
      teachers.reload();
    } catch (e) {
      setError(e);
    }
  };

  const recommend = (id: number) =>
    api
      .get<TeacherRecommendation>(`/teachers/recommend/${id}?language=${teachLang}`)
      .then((r) => {
        setRec(r);
        setModuleId(id);
      })
      .catch(setError);

  const assign = (teacherId: number) =>
    api
      .post(`/teachers/assign/${moduleId}`, { teacher_id: teacherId, hours: assignHours[teacherId] ?? 0 })
      .then(() => {
        teachers.reload();
        syllabus.reload();
        if (moduleId) recommend(moduleId);
      })
      .catch(setError);

  return (
    <div className="space-y-4">
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}

      <Card title={t("teachers.recommend")}>
        <p className="mb-3 text-xs text-ink-soft">
          ⓘ {t("teachers.decision_note")}. Подбор учитывает только навыки, уровень, язык и
          свободные часы.
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="label">{t("common.language")}</span>
            <select className="input mt-1" value={teachLang} onChange={(e) => setTeachLang(e.target.value as Lang)}>
              {LANGS.map((l) => (
                <option key={l} value={l}>
                  {l}
                </option>
              ))}
            </select>
          </label>
          <Async state={syllabus} onRetry={syllabus.reload}>
            {(s) => (
              <div className="flex flex-wrap gap-2">
                {s?.modules.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className={`btn ${moduleId === m.id ? "btn-primary" : ""}`}
                    onClick={() => recommend(m.id)}
                  >
                    {m.code} ({m.total_hours} ч)
                  </button>
                ))}
              </div>
            )}
          </Async>
        </div>

        {rec && (
          <div className="mt-4">
            <h3 className="text-sm font-semibold">
              {rec.module_title} — {t("teachers.top3")}
            </h3>
            <p className="text-xs text-ink-soft">
              {t("nav.gaps")}: {rec.required_skills.join(", ") || "—"} · {t("common.level")}:{" "}
              {rec.required_level} · {rec.hours_needed} {t("common.hours")}
            </p>
            {rec.teacher_training_needed && (
              <p className="mt-2 rounded border border-warn bg-warn-light p-2 text-sm text-warn">
                ⚠ {t("teachers.training_needed")} — {rec.note}
              </p>
            )}
            <ol className="mt-2 space-y-2">
              {rec.recommendations.map((r, i) => (
                <li key={r.teacher_id} className="rounded-md border border-line p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-sm font-semibold">
                      {i + 1}. {r.name}
                    </h4>
                    <div className="flex flex-wrap gap-1">
                      <Badge tone="brand">score {r.score}</Badge>
                      <Badge tone="neutral">{r.skill_level}</Badge>
                      <Badge tone={r.free_hours >= rec.hours_needed ? "good" : "warn"}>
                        {t("teachers.free_hours")}: {r.free_hours}
                      </Badge>
                    </div>
                  </div>
                  <ul className="mt-1 list-disc pl-5 text-xs text-ink-soft">
                    {r.reasons.map((reason, k) => (
                      <li key={k}>{reason}</li>
                    ))}
                  </ul>
                  {r.warnings.map((w, k) => (
                    <p key={k} className="mt-1 text-xs text-warn">
                      ⚠ {w}
                    </p>
                  ))}
                  <div className="mt-2 flex flex-wrap items-end gap-2">
                    <label className="text-sm">
                      <span className="label">{t("common.hours")}</span>
                      <input
                        type="number"
                        min={0}
                        className="input mt-1 w-28"
                        value={assignHours[r.teacher_id] ?? rec.hours_needed}
                        onChange={(e) =>
                          setAssignHours((h) => ({ ...h, [r.teacher_id]: Number(e.target.value) }))
                        }
                      />
                    </label>
                    <button type="button" className="btn btn-primary" onClick={() => assign(r.teacher_id)}>
                      {t("teachers.assign")}
                    </button>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        )}
      </Card>

      <Card title={editingId ? t("common.edit") : t("teachers.recommend")}>
        <form
          className="grid gap-3 md:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            save();
          }}
        >
          <label className="text-sm">
            <span className="label">name</span>
            <input className="input mt-1" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </label>
          <label className="text-sm">
            <span className="label">skills (comma separated keys)</span>
            <input className="input mt-1" value={form.skills} onChange={(e) => setForm({ ...form, skills: e.target.value })} placeholder="plc_diagnostics, scada" />
          </label>
          <label className="text-sm">
            <span className="label">{t("common.level")}</span>
            <select className="input mt-1" value={form.skill_level} onChange={(e) => setForm({ ...form, skill_level: e.target.value as Level })}>
              {LEVELS.map((l) => (
                <option key={l} value={l}>
                  {t(`levels.${l}`, l)}
                </option>
              ))}
            </select>
          </label>
          <fieldset className="text-sm">
            <legend className="label">{t("common.language")}</legend>
            <div className="mt-1 flex gap-3">
              {LANGS.map((l) => (
                <label key={l} className="flex items-center gap-1">
                  <input
                    type="checkbox"
                    checked={form.languages.includes(l)}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        languages: e.target.checked
                          ? [...form.languages, l]
                          : form.languages.filter((x) => x !== l),
                      })
                    }
                  />
                  {l}
                </label>
              ))}
            </div>
          </fieldset>
          <label className="text-sm">
            <span className="label">max_hours</span>
            <input type="number" min={0} className="input mt-1" value={form.max_hours} onChange={(e) => setForm({ ...form, max_hours: Number(e.target.value) })} />
          </label>
          <label className="text-sm">
            <span className="label">assigned_hours</span>
            <input type="number" min={0} className="input mt-1" value={form.assigned_hours} onChange={(e) => setForm({ ...form, assigned_hours: Number(e.target.value) })} />
          </label>
          <div className="flex gap-2 md:col-span-2">
            <button type="submit" className="btn btn-primary">
              {t("common.save")}
            </button>
            {editingId && (
              <button type="button" className="btn" onClick={() => { setEditingId(null); setForm({ ...BLANK }); }}>
                {t("common.cancel")}
              </button>
            )}
          </div>
        </form>
      </Card>

      <Async state={teachers} onRetry={teachers.reload} isEmpty={(d) => d.length === 0}>
        {(data) => (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <caption className="sr-only">{t("nav.teachers")}</caption>
              <thead>
                <tr>
                  {["name", "skills", t("common.level"), t("common.language"), t("teachers.free_hours"), t("common.actions")].map((h) => (
                    <th key={h} scope="col" className="border border-line bg-paper p-2 text-left text-xs">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.map((teacher) => (
                  <tr key={teacher.id}>
                    <th scope="row" className="border border-line p-2 text-left font-medium">
                      {teacher.name} {teacher.is_sample && <SampleTag />}
                    </th>
                    <td className="border border-line p-2 text-xs">{teacher.skills.join(", ")}</td>
                    <td className="border border-line p-2 text-xs">{teacher.skill_level}</td>
                    <td className="border border-line p-2 text-xs">{teacher.languages.join(", ")}</td>
                    <td className="border border-line p-2 text-xs tabular-nums">
                      {teacher.free_hours} / {teacher.max_hours}
                      {teacher.overloaded && <Badge tone="bad">⚠ {t("teachers.overload")}</Badge>}
                    </td>
                    <td className="border border-line p-2">
                      <div className="flex gap-1">
                        <button
                          type="button"
                          className="btn px-2 py-0.5 text-xs"
                          onClick={() => {
                            setEditingId(teacher.id);
                            setForm({
                              name: teacher.name,
                              skills: teacher.skills.join(", "),
                              skill_level: teacher.skill_level,
                              languages: teacher.languages,
                              max_hours: teacher.max_hours,
                              assigned_hours: teacher.assigned_hours,
                              note: teacher.note ?? "",
                            });
                          }}
                        >
                          ✎
                        </button>
                        <button
                          type="button"
                          className="btn px-2 py-0.5 text-xs"
                          onClick={() => api.del(`/teachers/${teacher.id}`).then(teachers.reload).catch(setError)}
                          aria-label={`${t("common.reject")} ${teacher.name}`}
                        >
                          🗑
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Async>
    </div>
  );
}
