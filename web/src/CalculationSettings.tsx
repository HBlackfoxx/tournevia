import { useState } from 'react';
import { api } from './api';
import { t, useLanguage } from './i18n';

/** One whole-number company setting: its field, what it does, and its own Save button. */
function NumberSetting({
  id,
  label,
  unit,
  max,
  value: current,
  hint,
  invalid,
  save,
  onSave,
}: {
  id: string;
  label: string;
  unit: string;
  max: number;
  value: number;
  hint: string;
  invalid: string;
  save: string;
  /** Saves the number and returns what to confirm. */
  onSave: (value: number) => Promise<string>;
}) {
  const [value, setValue] = useState(String(current)),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [saved, setSaved] = useState('');
  const chosen = Number(value);
  const valid = /^\d{1,3}$/.test(value.trim()) && chosen <= max;
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (!valid) return;
        setBusy(true);
        setError('');
        setSaved('');
        try {
          setSaved(await onSave(chosen));
        } catch (e) {
          setError(e instanceof Error ? e.message : t('Request could not be completed'));
        } finally {
          setBusy(false);
        }
      }}
    >
      <label htmlFor={id}>{label}</label>
      <span className="input-unit">
        <input
          id={id}
          type="number"
          inputMode="numeric"
          min={0}
          max={max}
          step={1}
          value={value}
          disabled={busy}
          aria-invalid={!valid}
          aria-describedby={`${id}-hint`}
          onChange={(e) => {
            setValue(e.target.value);
            setSaved('');
          }}
        />
        <span>{unit}</span>
      </span>
      <p id={`${id}-hint`} className="field-hint">
        {hint}
      </p>
      {!valid && (
        <p role="alert" className="error">
          {invalid}
        </p>
      )}
      <button disabled={busy || !valid || chosen === current}>{busy ? t('Saving…') : save}</button>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {saved && <p role="status">{saved}</p>}
    </form>
  );
}

/**
 * What the company's calculations keep to: the safety margin before each window ends, and what is added to
 * travel times. Saved plans keep the values they were calculated with.
 */
export function CalculationSettings({
  minutes,
  percent,
  onChanged,
}: {
  minutes: number;
  percent: number;
  onChanged: () => void;
}) {
  useLanguage();
  const put = async (path: string, body: object) => {
    await api(path, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    onChanged();
  };
  return (
    <section className="workspace calculation-settings">
      <h2>{t('Calculation')}</h2>
      <p>{t('What every new calculation keeps to. Saved plans keep what they were calculated with.')}</p>
      <NumberSetting
        id="safety-margin"
        label={t('Safety margin before each window ends')}
        unit={t('min')}
        max={120}
        value={minutes}
        hint={t(
          'Each delivery is planned to start at least this long before its window ends, so a delay on the road does not make it late. When the roads allow no such time, it is planned later within its window and its margin shows less. A delivery that can only be reached in its last minutes may stay unassigned: lower the margin to plan it. 0 plans up to the last minute.',
        )}
        invalid={t('Enter whole minutes from 0 to 120.')}
        save={t('Save the safety margin')}
        onSave={async (chosen) => {
          await put('workspace/safety-margin', { minutes: chosen });
          return t('New calculations keep {0} min before each window ends.', chosen);
        }}
      />
      <NumberSetting
        id="travel-time"
        label={t('Extra travel time')}
        unit="%"
        max={100}
        value={percent}
        hint={t(
          'Travel times are estimated from the roads and know no traffic. Compare a few planned days with the real ones: if your trucks need 12 minutes for a planned 10, enter 20. Planned times already include the percentage they were calculated with: with 20 included, the same difference means 44. It lengthens every trip in new calculations, with its driving time and hourly cost. 0 keeps the estimates as they are.',
        )}
        invalid={t('Enter a whole percentage from 0 to 100.')}
        save={t('Save the extra travel time')}
        onSave={async (chosen) => {
          await put('workspace/travel-time', { percent: chosen });
          return t('New calculations add {0}% to every travel time.', chosen);
        }}
      />
    </section>
  );
}
