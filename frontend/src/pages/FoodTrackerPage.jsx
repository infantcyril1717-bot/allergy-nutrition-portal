import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { Icon } from '../components/Icons'
import { formatBound, formatDateTime, todayISO } from '../utils/formatters'

export function FoodTrackerPage({ onDataChange }) {
  const [selectedDate, setSelectedDate] = useState(todayISO())
  const [logs, setLogs] = useState([])
  const [summary, setSummary] = useState(null)
  const [units, setUnits] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // Search / form state
  const [entryMode, setEntryMode] = useState('usda') // 'usda' | 'manual' | 'unverified'
  const [searchTerm, setSearchTerm] = useState('')
  const [searchResults, setSearchResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [selectedFood, setSelectedFood] = useState(null)

  const [foodName, setFoodName] = useState('')
  const [quantity, setQuantity] = useState('100')
  const [unit, setUnit] = useState('g')
  const [gramsPerServing, setGramsPerServing] = useState('')
  const [mealType, setMealType] = useState('breakfast')
  const [notes, setNotes] = useState('')
  const [manualKcal, setManualKcal] = useState('')
  const [manualProtein, setManualProtein] = useState('')
  const [manualCarbs, setManualCarbs] = useState('')
  const [manualFat, setManualFat] = useState('')
  const [saving, setSaving] = useState(false)
  const [editingId, setEditingId] = useState(null)

  const loadDay = useCallback(async (dateStr) => {
    setLoading(true)
    setError('')
    try {
      const [dayLogs, daySummary, unitRes] = await Promise.all([
        api.getFoodLogs(dateStr),
        api.getNutritionSummary(dateStr),
        api.getUnits(),
      ])
      setLogs(dayLogs)
      setSummary(daySummary)
      setUnits(unitRes.units || [])
    } catch (err) {
      setError(err.message || 'Failed to load daily food logs.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      api.getFoodLogs(selectedDate),
      api.getNutritionSummary(selectedDate),
      api.getUnits(),
    ])
      .then(([dayLogs, daySummary, unitRes]) => {
        if (!active) return
        setLogs(dayLogs)
        setSummary(daySummary)
        setUnits(unitRes.units || [])
      })
      .catch((err) => {
        if (active) setError(err.message || 'Failed to load daily food logs.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [selectedDate])

  useEffect(() => {
    if (entryMode !== 'usda') return
    let active = true
    const timer = window.setTimeout(async () => {
      setSearching(true)
      try {
        const res = await api.searchFoods(searchTerm, 15)
        if (active) setSearchResults(res.results || [])
      } catch {
        if (active) setSearchResults([])
      } finally {
        if (active) setSearching(false)
      }
    }, 220)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [searchTerm, entryMode])

  const resetForm = () => {
    setEditingId(null)
    setSelectedFood(null)
    setFoodName('')
    setQuantity('100')
    setUnit('g')
    setGramsPerServing('')
    setNotes('')
    setManualKcal('')
    setManualProtein('')
    setManualCarbs('')
    setManualFat('')
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setSuccess('')

    const qtyNum = Number(quantity)
    if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
      setError('Please enter a valid positive quantity.')
      return
    }
    if (entryMode === 'usda' && !selectedFood && !editingId) {
      setError('Select a food from the USDA search results, or switch to Manual Label / Custom entry.')
      return
    }
    const resolvedName = (entryMode === 'usda' && selectedFood ? selectedFood.description : foodName).trim()
    if (!resolvedName) {
      setError('Please provide a food name.')
      return
    }

    const body = {
      food_name: resolvedName,
      usda_fdc_id: entryMode === 'usda' && selectedFood ? selectedFood.fdc_id : null,
      quantity: qtyNum,
      unit,
      grams_per_serving: unit === 'serving' && gramsPerServing ? Number(gramsPerServing) : null,
      meal_type: mealType,
      log_date: selectedDate,
      notes: notes.trim() || null,
    }

    if (entryMode === 'manual') {
      if (
        manualKcal === '' ||
        manualProtein === '' ||
        manualCarbs === '' ||
        manualFat === ''
      ) {
        setError('Enter all four nutrition label values (calories, protein, carbs, fat).')
        return
      }
      body.manual_kcal = Number(manualKcal)
      body.manual_protein_g = Number(manualProtein)
      body.manual_carbs_g = Number(manualCarbs)
      body.manual_fat_g = Number(manualFat)
    }

    setSaving(true)
    try {
      if (editingId) {
        await api.updateFoodLog(editingId, body)
        setSuccess('Food entry updated and nutrition recalculated.')
      } else {
        await api.createFoodLog(body)
        setSuccess('Food entry logged.')
      }
      resetForm()
      await loadDay(selectedDate)
      if (onDataChange) onDataChange()
    } catch (err) {
      setError(err.message || 'Could not save food entry.')
    } finally {
      setSaving(false)
    }
  }

  const handleEdit = (item) => {
    setEditingId(item.id)
    setFoodName(item.food_name)
    setQuantity(String(item.quantity))
    setUnit(item.unit)
    setMealType(item.meal_type)
    setNotes(item.notes || '')
    if (item.usda_fdc_id) {
      setEntryMode('usda')
      setSelectedFood({ fdc_id: item.usda_fdc_id, description: item.food_name })
    } else if (item.nutrition_source === 'manual_label') {
      setEntryMode('manual')
      setSelectedFood(null)
      setManualKcal(item.kcal ?? '')
      setManualProtein(item.protein_g ?? '')
      setManualCarbs(item.carbs_g ?? '')
      setManualFat(item.fat_g ?? '')
    } else {
      setEntryMode('unverified')
      setSelectedFood(null)
    }
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this food log entry?')) return
    setError('')
    try {
      await api.deleteFoodLog(id)
      setSuccess('Food entry deleted.')
      await loadDay(selectedDate)
      if (onDataChange) onDataChange()
    } catch (err) {
      setError(err.message || 'Could not delete entry.')
    }
  }

  const totals = summary?.totals || { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, unverified_entries_count: 0 }
  const activeUnitInfo = units.find((u) => u.unit === unit)

  return (
    <div className="subpage">
      <div className="subpage__header subpage__header--row">
        <div>
          <h1 className="subpage__title">Daily Food Tracking</h1>
          <p className="subpage__subtitle">
            Log meals using offline USDA FoodData Central SR Legacy data (7,793 foods)
          </p>
        </div>
        <div className="form-field">
          <label htmlFor="log-date-picker" className="form-label">Viewing Date</label>
          <input
            id="log-date-picker"
            type="date"
            className="form-input"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
          />
        </div>
      </div>

      {error && <div className="banner banner--error" role="alert">{error}</div>}
      {success && <div className="banner banner--safe">{success}</div>}

      {/* Daily nutrition summary cards */}
      <section className="dashboard__summary-grid" aria-label="Daily nutrition totals">
        <article className="card summary-card">
          <div className="summary-card__top">
            <span className="summary-card__label">Calories</span>
            <span className="badge badge--safe">kcal</span>
          </div>
          <div className="summary-card__value">{totals.kcal}</div>
          <p className="summary-card__trend summary-card__trend--neutral">
            Target: {formatBound(summary?.targets?.kcal, 'kcal')}
          </p>
        </article>
        <article className="card summary-card">
          <div className="summary-card__top">
            <span className="summary-card__label">Protein</span>
            <span className="badge badge--info">g</span>
          </div>
          <div className="summary-card__value">{totals.protein_g} g</div>
          <p className="summary-card__trend summary-card__trend--neutral">
            Target: {formatBound(summary?.targets?.protein_g, 'g')}
          </p>
        </article>
        <article className="card summary-card">
          <div className="summary-card__top">
            <span className="summary-card__label">Carbohydrates</span>
            <span className="badge badge--neutral">g</span>
          </div>
          <div className="summary-card__value">{totals.carbs_g} g</div>
          <p className="summary-card__trend summary-card__trend--neutral">
            Target: {formatBound(summary?.targets?.carbs_g, 'g')}
          </p>
        </article>
        <article className="card summary-card">
          <div className="summary-card__top">
            <span className="summary-card__label">Fat</span>
            <span className="badge badge--warn">g</span>
          </div>
          <div className="summary-card__value">{totals.fat_g} g</div>
          <p className="summary-card__trend summary-card__trend--neutral">
            Target: {formatBound(summary?.targets?.fat_g, 'g')}
          </p>
        </article>
      </section>

      {(totals.unverified_entries_count > 0 || totals.label_entries_count > 0) && (
        <div className="banner banner--info">
          <span>
            {totals.label_entries_count > 0
              ? `${totals.label_entries_count} user-entered label entry/entries (${totals.label_kcal} kcal) are tracked separately from USDA-verified entries (${totals.usda_verified_kcal ?? totals.kcal} kcal). `
              : ''}
            {totals.unverified_entries_count > 0
              ? `${totals.unverified_entries_count} unverified custom entry/entries excluded from totals — nutrition values are never invented.`
              : ''}
          </span>
        </div>
      )}

      {/* Add / Edit Food Entry Form */}
      <section className="card info-card">
        <div className="subpage__header--row" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <h2 className="info-card__title">{editingId ? 'Edit Food Entry' : 'Log Food Entry'}</h2>
          <div className="plans-panel__filters">
            {[
              { id: 'usda', label: 'USDA Lookup' },
              { id: 'manual', label: 'Manual Label' },
              { id: 'unverified', label: 'Unverified Custom' },
            ].map((m) => (
              <button
                key={m.id}
                type="button"
                className={`filter-pill ${entryMode === m.id ? 'filter-pill--active' : ''}`}
                onClick={() => setEntryMode(m.id)}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        <form className="form-stack" onSubmit={handleSubmit}>
          {entryMode === 'usda' && (
            <div className="form-field">
              <label htmlFor="usda-search-input" className="form-label">
                Search USDA SR Legacy Foods (7,793 entries)
              </label>
              <input
                id="usda-search-input"
                type="search"
                className="form-input"
                placeholder="Search e.g. banana, cooked lentils, oats, chicken breast..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
              {selectedFood && (
                <div className="banner banner--safe" style={{ marginTop: 6 }}>
                  <span>
                    Selected: <strong>{selectedFood.description}</strong> (FDC:{selectedFood.fdc_id})
                  </span>
                  <button type="button" className="btn btn--secondary btn--sm" onClick={() => setSelectedFood(null)}>
                    Change
                  </button>
                </div>
              )}
              {!selectedFood && (
                <div className="search-dropdown">
                  {searching ? (
                    <div className="form-hint" style={{ padding: 10 }}>Searching USDA dataset...</div>
                  ) : searchResults.length === 0 ? (
                    <div className="form-hint" style={{ padding: 10 }}>No USDA matches found.</div>
                  ) : (
                    searchResults.map((item) => (
                      <button
                        key={item.fdc_id}
                        type="button"
                        className="search-dropdown__item"
                        onClick={() => {
                          setSelectedFood(item)
                          setFoodName(item.description)
                        }}
                      >
                        <span className="search-dropdown__title">{item.description}</span>
                        <span className="search-dropdown__meta">
                          FDC:{item.fdc_id} · Per 100g: {item.per_100g.kcal} kcal · P {item.per_100g.protein_g}g · C{' '}
                          {item.per_100g.carbs_g}g · F {item.per_100g.fat_g}g
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
          )}

          {entryMode !== 'usda' && (
            <div className="form-field">
              <label htmlFor="custom-food-name" className="form-label">Food Name</label>
              <input
                id="custom-food-name"
                type="text"
                className="form-input"
                placeholder="e.g. Homemade dal khichdi"
                value={foodName}
                onChange={(e) => setFoodName(e.target.value)}
                required
              />
            </div>
          )}

          {entryMode === 'manual' && (
            <div className="form-grid form-grid--4">
              <div className="form-field">
                <label className="form-label" htmlFor="manual-kcal">Calories (kcal)</label>
                <input id="manual-kcal" type="number" step="0.1" min="0" className="form-input" value={manualKcal} onChange={(e) => setManualKcal(e.target.value)} required />
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="manual-protein">Protein (g)</label>
                <input id="manual-protein" type="number" step="0.1" min="0" className="form-input" value={manualProtein} onChange={(e) => setManualProtein(e.target.value)} required />
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="manual-carbs">Carbs (g)</label>
                <input id="manual-carbs" type="number" step="0.1" min="0" className="form-input" value={manualCarbs} onChange={(e) => setManualCarbs(e.target.value)} required />
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="manual-fat">Fat (g)</label>
                <input id="manual-fat" type="number" step="0.1" min="0" className="form-input" value={manualFat} onChange={(e) => setManualFat(e.target.value)} required />
              </div>
            </div>
          )}

          {entryMode === 'unverified' && (
            <div className="banner banner--info">
              <span>This entry will be stored with <code>nutrition_verified = false</code> and blank macro values — no nutrition numbers will be invented.</span>
            </div>
          )}

          <div className="form-grid form-grid--4">
            <div className="form-field">
              <label htmlFor="food-qty" className="form-label">Quantity</label>
              <input
                id="food-qty"
                type="number"
                step="0.01"
                min="0.01"
                className="form-input"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                required
              />
            </div>
            <div className="form-field">
              <label htmlFor="food-unit" className="form-label">Unit</label>
              <select id="food-unit" className="form-select" value={unit} onChange={(e) => setUnit(e.target.value)}>
                {(units.length > 0 ? units : [{ unit: 'g', label: 'grams (g)' }]).map((u) => (
                  <option key={u.unit} value={u.unit}>
                    {u.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="food-meal-type" className="form-label">Meal Type</label>
              <select id="food-meal-type" className="form-select" value={mealType} onChange={(e) => setMealType(e.target.value)}>
                <option value="breakfast">Breakfast</option>
                <option value="lunch">Lunch</option>
                <option value="dinner">Dinner</option>
                <option value="snacks">Snacks</option>
              </select>
            </div>
            {unit === 'serving' ? (
              <div className="form-field">
                <label htmlFor="food-serving-g" className="form-label">Grams per Serving</label>
                <input
                  id="food-serving-g"
                  type="number"
                  step="0.1"
                  min="1"
                  className="form-input"
                  placeholder="Optional"
                  value={gramsPerServing}
                  onChange={(e) => setGramsPerServing(e.target.value)}
                />
              </div>
            ) : (
              <div className="form-field">
                <label htmlFor="food-notes" className="form-label">Notes (optional)</label>
                <input
                  id="food-notes"
                  type="text"
                  className="form-input"
                  placeholder="Prep notes or brand"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>
            )}
          </div>
          {activeUnitInfo && <p className="form-hint">Unit conversion: {activeUnitInfo.note}</p>}

          <div className="form-actions">
            <button type="submit" className="btn btn--primary" disabled={saving}>
              <Icon name="plus" size={16} />
              {saving ? 'Saving...' : editingId ? 'Update Entry' : 'Add Food Entry'}
            </button>
            {editingId && (
              <button type="button" className="btn btn--secondary" onClick={resetForm}>
                Cancel Edit
              </button>
            )}
          </div>
        </form>
      </section>

      {/* Food Log History Table */}
      <section className="card info-card">
        <h2 className="info-card__title">Food Log for {selectedDate}</h2>
        {loading ? (
          <div className="loading-state">Loading food entries...</div>
        ) : logs.length === 0 ? (
          <div className="subpage__empty">No food entries logged for {selectedDate}.</div>
        ) : (
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Meal</th>
                  <th>Food</th>
                  <th>Amount</th>
                  <th>Calories</th>
                  <th>Macros (P/C/F)</th>
                  <th>Source</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((item) => (
                  <tr key={item.id}>
                    <td style={{ textTransform: 'capitalize', fontWeight: 600 }}>{item.meal_type}</td>
                    <td>
                      <strong>{item.food_name}</strong>
                      <div className="form-hint">{formatDateTime(item.consumed_at)}</div>
                      {item.notes && <div className="form-hint">{item.notes}</div>}
                    </td>
                    <td>
                      {item.quantity} {item.unit}
                      {item.grams_equivalent != null && (
                        <div className="form-hint">≈ {item.grams_equivalent} g</div>
                      )}
                    </td>
                    <td>{item.nutrition_verified || item.nutrition_source === 'manual_label' ? `${item.kcal} kcal` : '—'}</td>
                    <td>
                      {item.nutrition_verified || item.nutrition_source === 'manual_label'
                        ? `${item.protein_g}g / ${item.carbs_g}g / ${item.fat_g}g`
                        : 'Not estimated'}
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          item.nutrition_source === 'usda_sr_legacy_2018_04'
                            ? 'badge--safe'
                            : item.nutrition_source === 'manual_label'
                              ? 'badge--info'
                              : 'badge--warn'
                        }`}
                      >
                        {item.nutrition_source === 'usda_sr_legacy_2018_04'
                          ? `USDA Verified (FDC:${item.usda_fdc_id})`
                          : item.nutrition_source === 'manual_label'
                            ? 'Label (Unverified)'
                            : 'Unverified'}
                      </span>
                    </td>
                    <td>
                      <div className="form-actions">
                        <button type="button" className="btn btn--secondary btn--sm" onClick={() => handleEdit(item)}>
                          <Icon name="edit" size={13} /> Edit
                        </button>
                        <button type="button" className="btn btn--danger btn--sm" onClick={() => handleDelete(item.id)}>
                          <Icon name="trash" size={13} /> Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {summary?.calculation_note && <p className="form-hint">{summary.calculation_note}</p>}
    </div>
  )
}
