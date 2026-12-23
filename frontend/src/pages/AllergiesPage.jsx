import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { Icon } from '../components/Icons'
import { useAuth } from '../context/AuthContext'

export function AllergiesPage({ searchQuery = '', onDataChange }) {
  const { profile, refreshProfile } = useAuth()
  const [allergies, setAllergies] = useState([])
  const [vocabulary, setVocabulary] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [name, setName] = useState('peanut')
  const [severity, setSeverity] = useState('Severe')
  const [reaction, setReaction] = useState('')
  const [avoidNotes, setAvoidNotes] = useState('')
  const [diagnosedYear, setDiagnosedYear] = useState('')
  const [saving, setSaving] = useState(false)

  const [editingId, setEditingId] = useState(null)
  const [editDraft, setEditDraft] = useState({ severity: 'Severe', reaction: '', avoid_notes: '', diagnosed_year: '' })

  const loadData = async () => {
    setLoading(true)
    setError('')
    try {
      const [items, vocab] = await Promise.all([api.getAllergies(), api.getAllergenVocabulary()])
      setAllergies(items)
      setVocabulary(vocab.allergens || [])
    } catch (err) {
      setError(err.message || 'Failed to load allergies.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    Promise.all([api.getAllergies(), api.getAllergenVocabulary()])
      .then(([items, vocab]) => {
        if (!active) return
        setAllergies(items)
        setVocabulary(vocab.allergens || [])
      })
      .catch((err) => {
        if (active) setError(err.message || 'Failed to load allergies.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const notifyChanged = async () => {
    await refreshProfile()
    if (onDataChange) onDataChange()
  }

  const handleAdd = async (event) => {
    event.preventDefault()
    setError('')
    setSuccess('')
    if (!name.trim()) {
      setError('Please select or enter a supported allergen.')
      return
    }
    setSaving(true)
    try {
      await api.addAllergy({
        name: name.trim(),
        severity,
        reaction: reaction.trim() || null,
        avoid_notes: avoidNotes.trim() || null,
        diagnosed_year: diagnosedYear.trim() || null,
      })
      setReaction('')
      setAvoidNotes('')
      setDiagnosedYear('')
      setSuccess('Allergy recorded. Any existing meal plans were flagged as stale for safety re-screening.')
      await loadData()
      await notifyChanged()
    } catch (err) {
      setError(err.message || 'Could not add allergy.')
    } finally {
      setSaving(false)
    }
  }

  const handleConfirmNone = async () => {
    setError('')
    setSuccess('')
    setSaving(true)
    try {
      await api.confirmNoAllergies()
      setSuccess('Declaration saved: you confirmed no known food allergies.')
      await notifyChanged()
    } catch (err) {
      setError(err.message || 'Could not confirm declaration.')
    } finally {
      setSaving(false)
    }
  }

  const startEdit = (item) => {
    setEditingId(item.id)
    setEditDraft({
      severity: item.severity,
      reaction: item.reaction || '',
      avoid_notes: item.avoid_notes || '',
      diagnosed_year: item.diagnosed_year || '',
    })
  }

  const handleSaveEdit = async (id) => {
    setError('')
    setSuccess('')
    try {
      await api.updateAllergy(id, {
        severity: editDraft.severity,
        reaction: editDraft.reaction.trim() || null,
        avoid_notes: editDraft.avoid_notes.trim() || null,
        diagnosed_year: editDraft.diagnosed_year.trim() || null,
      })
      setEditingId(null)
      setSuccess('Allergy updated.')
      await loadData()
      await notifyChanged()
    } catch (err) {
      setError(err.message || 'Failed to update allergy.')
    }
  }

  const handleDelete = async (item) => {
    if (!window.confirm(`Remove allergy "${item.allergen_key}" from your profile?`)) return
    setError('')
    setSuccess('')
    try {
      await api.deleteAllergy(item.id)
      setSuccess(`Removed allergy "${item.allergen_key}". Existing meal plans were flagged as stale.`)
      await loadData()
      await notifyChanged()
    } catch (err) {
      setError(err.message || 'Failed to remove allergy.')
    }
  }

  const q = searchQuery.trim().toLowerCase()
  const filtered = allergies.filter(
    (item) =>
      !q ||
      item.allergen_key.toLowerCase().includes(q) ||
      item.raw_name.toLowerCase().includes(q) ||
      item.severity.toLowerCase().includes(q) ||
      (item.reaction || '').toLowerCase().includes(q) ||
      (item.avoid_notes || '').toLowerCase().includes(q),
  )

  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">My Allergies</h1>
        <p className="subpage__subtitle">
          Validated against the AI/ML engine&apos;s supported allergen vocabulary (10 canonical groups)
        </p>
      </div>

      <div className="banner banner--warn">
        <div>
          <strong>Important Allergy Safety Notice:</strong> The integrated USDA FoodData Central SR
          Legacy dataset provides nutrient values only and cannot verify allergen absence or
          cross-contact status. If you declare <strong>any</strong> allergy, the AI/ML engine safely
          blocks all meal drafts (<code>NO_ELIGIBLE_OPTION</code>) rather than guessing. Never omit
          a real allergy just to generate a meal plan.
        </div>
      </div>

      {error && <div className="banner banner--error" role="alert">{error}</div>}
      {success && <div className="banner banner--safe">{success}</div>}

      <section className="card info-card">
        <h2 className="info-card__title">Add Food Allergy</h2>
        <form className="form-grid form-grid--3" onSubmit={handleAdd}>
          <div className="form-field">
            <label htmlFor="allergy-name" className="form-label">Allergen (engine vocabulary)</label>
            <select
              id="allergy-name"
              className="form-select"
              value={name}
              onChange={(e) => setName(e.target.value)}
            >
              {vocabulary.map((v) => (
                <option key={v.key} value={v.key}>
                  {v.label} ({v.key})
                </option>
              ))}
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="allergy-severity" className="form-label">Severity</label>
            <select
              id="allergy-severity"
              className="form-select"
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
            >
              <option value="Severe">Severe</option>
              <option value="Moderate">Moderate</option>
              <option value="Mild">Mild</option>
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="allergy-year" className="form-label">Diagnosed Year (optional)</label>
            <input
              id="allergy-year"
              type="text"
              className="form-input"
              placeholder="e.g. 2021"
              maxLength={10}
              value={diagnosedYear}
              onChange={(e) => setDiagnosedYear(e.target.value)}
            />
          </div>
          <div className="form-field">
            <label htmlFor="allergy-reaction" className="form-label">Typical Reaction (optional)</label>
            <input
              id="allergy-reaction"
              type="text"
              className="form-input"
              placeholder="e.g. Hives, swelling, GI discomfort"
              value={reaction}
              onChange={(e) => setReaction(e.target.value)}
            />
          </div>
          <div className="form-field form-field--full">
            <label htmlFor="allergy-notes" className="form-label">Avoidance Notes (optional)</label>
            <input
              id="allergy-notes"
              type="text"
              className="form-input"
              placeholder="e.g. Strict avoidance of oils and shared lines"
              value={avoidNotes}
              onChange={(e) => setAvoidNotes(e.target.value)}
            />
          </div>
          <div className="form-actions form-field--full">
            <button type="submit" className="btn btn--primary" disabled={saving}>
              <Icon name="plus" size={16} />
              {saving ? 'Saving...' : 'Add Allergy'}
            </button>
            {allergies.length === 0 && !profile?.allergies_declared && (
              <button
                type="button"
                className="btn btn--secondary"
                onClick={handleConfirmNone}
                disabled={saving}
              >
                <Icon name="checkCircle" size={16} />
                Confirm I Have No Known Allergies
              </button>
            )}
            {allergies.length === 0 && profile?.allergies_declared && (
              <span className="badge badge--safe">Declaration completed: No allergies declared</span>
            )}
          </div>
        </form>
      </section>

      {loading ? (
        <div className="card loading-state">Loading your allergies...</div>
      ) : filtered.length === 0 ? (
        <div className="card subpage__empty">
          {allergies.length === 0
            ? profile?.allergies_declared
              ? 'You have confirmed zero known allergies. Add an allergy above at any time if your profile changes.'
              : 'No allergies recorded yet. Please add your allergies above or confirm you have none so recommendations can run safely.'
            : 'No recorded allergies match your search.'}
        </div>
      ) : (
        <div className="allergy-cards-grid">
          {filtered.map((item) => {
            const isSevere = item.severity === 'Severe'
            const isEditing = editingId === item.id
            return (
              <article key={item.id} className="card allergy-profile-card">
                <div className="allergy-profile-card__top">
                  <span className="allergy-profile-card__icon" aria-hidden="true">
                    <Icon name="shieldAlert" size={18} />
                  </span>
                  <span className={`badge ${isSevere ? 'badge--danger' : 'badge--warn'}`}>
                    {item.severity}
                  </span>
                </div>
                <h2 className="allergy-profile-card__name">
                  {item.allergen_key.replace('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase())}
                </h2>
                <p className="allergy-profile-card__category">
                  Key: <code>{item.allergen_key}</code>
                  {item.diagnosed_year ? ` · Recorded ${item.diagnosed_year}` : ''}
                </p>

                {isEditing ? (
                  <div className="form-stack">
                    <select
                      className="form-select"
                      value={editDraft.severity}
                      onChange={(e) => setEditDraft((d) => ({ ...d, severity: e.target.value }))}
                    >
                      <option value="Severe">Severe</option>
                      <option value="Moderate">Moderate</option>
                      <option value="Mild">Mild</option>
                    </select>
                    <input
                      className="form-input"
                      placeholder="Diagnosed year"
                      value={editDraft.diagnosed_year}
                      onChange={(e) => setEditDraft((d) => ({ ...d, diagnosed_year: e.target.value }))}
                    />
                    <input
                      className="form-input"
                      placeholder="Typical reaction"
                      value={editDraft.reaction}
                      onChange={(e) => setEditDraft((d) => ({ ...d, reaction: e.target.value }))}
                    />
                    <input
                      className="form-input"
                      placeholder="Avoidance notes"
                      value={editDraft.avoid_notes}
                      onChange={(e) => setEditDraft((d) => ({ ...d, avoid_notes: e.target.value }))}
                    />
                    <div className="form-actions">
                      <button type="button" className="btn btn--primary btn--sm" onClick={() => handleSaveEdit(item.id)}>
                        Save
                      </button>
                      <button type="button" className="btn btn--secondary btn--sm" onClick={() => setEditingId(null)}>
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="allergy-profile-card__block">
                      <span className="allergy-profile-card__label">Typical Reaction</span>
                      <p>{item.reaction || 'Not specified'}</p>
                    </div>
                    <div className="allergy-profile-card__block">
                      <span className="allergy-profile-card__label">Avoidance Guidance</span>
                      <p>{item.avoid_notes || 'Strict avoidance recommended until verified by a professional.'}</p>
                    </div>
                    <div className="form-actions" style={{ marginTop: 'auto', paddingTop: 8 }}>
                      <button type="button" className="btn btn--secondary btn--sm" onClick={() => startEdit(item)}>
                        <Icon name="edit" size={14} /> Edit
                      </button>
                      <button type="button" className="btn btn--danger btn--sm" onClick={() => handleDelete(item)}>
                        <Icon name="trash" size={14} /> Remove
                      </button>
                    </div>
                  </>
                )}
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
