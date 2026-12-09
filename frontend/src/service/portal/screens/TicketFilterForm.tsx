// The search form above the resident's ticket list (task 30.23; R12.12, R23).
//
// Presentational: props in, markup out, no query, no router, no timers. `TicketListScreen` owns the draft
// values, the URL and the request. Every control has a visible `<label htmlFor>`; the form is a `search`
// landmark with its own name. A rejected filter (422 `invalid_date_range` or `invalid_filter`) is shown as
// an error line beside the fields it belongs to, with `aria-invalid` and `aria-describedby` on them and the
// word "Error:" before the text, so it never relies on colour alone.
import { useId, type Ref } from 'react';
import { errorTextKey } from '../formErrors';
import { usePortalTranslation } from '../portalI18n';
import {
  ALL_CATEGORIES_KEY,
  APARTMENT_LABEL_KEY,
  APARTMENT_MAX_LENGTH,
  STATUS_OPTIONS,
  filterErrorField,
  type CategoryOption,
  type FilterErrorCode,
  type TicketFilters,
} from './ticketListModel';

export interface TicketFilterFormProps {
  /** The values in the controls: typed, and not applied until Search. */
  readonly draft: TicketFilters;
  readonly onDraftChange: (next: TicketFilters) => void;
  readonly onSubmit: () => void;
  readonly onClear: () => void;
  /** The active categories of the form configuration, named in the current language. Empty until loaded. */
  readonly categories: readonly CategoryOption[];
  /** The code of the rejected filter, or null. */
  readonly errorCode: FilterErrorCode | null;
  /** Receives the first field, which takes focus when the customer opens the section (task 30.38). */
  readonly firstFieldRef?: Ref<HTMLInputElement> | undefined;
}

export function TicketFilterForm({ draft, onDraftChange, onSubmit, onClear, categories, errorCode, firstFieldRef }: TicketFilterFormProps) {
  const { t } = usePortalTranslation();
  const uid = useId();
  const id = (name: string): string => `${uid}-${name}`;
  const set = (patch: Partial<TicketFilters>): void => onDraftChange({ ...draft, ...patch });

  const errorField = errorCode === null ? null : filterErrorField(errorCode);
  const datesError = errorField === 'dates' ? id('dates-error') : undefined;
  const filtersError = errorField === 'filters' ? id('filters-error') : undefined;
  const errorText = errorCode === null ? '' : `${t('a11y.errorPrefix')} ${t(errorTextKey(errorCode))}`;

  // A category named in the address that the form configuration does not list (inactive, or not loaded yet)
  // stays selectable, so the select never shows "All" while the list is filtered.
  const unlisted = draft.categoryId !== '' && !categories.some((category) => category.id === draft.categoryId);

  return (
    <form
      className="portal-filters"
      role="search"
      aria-label={t('portal.list.filters.title')}
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <div className="portal-filter-group">
        <div className="portal-field">
          <label htmlFor={id('from')}>{t('portal.list.filters.dateFrom')}</label>
          <input
            id={id('from')}
            ref={firstFieldRef}
            name="date_from"
            type="date"
            value={draft.dateFrom}
            aria-invalid={datesError !== undefined ? 'true' : undefined}
            aria-describedby={datesError}
            onChange={(event) => set({ dateFrom: event.target.value })}
          />
        </div>
        <div className="portal-field">
          <label htmlFor={id('to')}>{t('portal.list.filters.dateTo')}</label>
          <input
            id={id('to')}
            name="date_to"
            type="date"
            value={draft.dateTo}
            aria-invalid={datesError !== undefined ? 'true' : undefined}
            aria-describedby={datesError}
            onChange={(event) => set({ dateTo: event.target.value })}
          />
        </div>
        {datesError !== undefined && (
          <p id={datesError} className="portal-error portal-filter-error">
            {errorText}
          </p>
        )}
      </div>

      <div className="portal-filter-group">
        <div className="portal-field">
          <label htmlFor={id('apartment')}>{t(APARTMENT_LABEL_KEY)}</label>
          <input
            id={id('apartment')}
            name="apartment"
            type="text"
            autoComplete="off"
            maxLength={APARTMENT_MAX_LENGTH}
            value={draft.apartment}
            aria-invalid={filtersError !== undefined ? 'true' : undefined}
            aria-describedby={filtersError}
            onChange={(event) => set({ apartment: event.target.value })}
          />
        </div>
        <div className="portal-field">
          <label htmlFor={id('category')}>{t('portal.list.category')}</label>
          <select
            id={id('category')}
            name="category_id"
            value={draft.categoryId}
            aria-invalid={filtersError !== undefined ? 'true' : undefined}
            aria-describedby={filtersError}
            onChange={(event) => set({ categoryId: event.target.value })}
          >
            <option value="">{t(ALL_CATEGORIES_KEY)}</option>
            {unlisted && <option value={draft.categoryId}>{t('portal.list.filters.selectedCategory')}</option>}
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
        </div>
        <div className="portal-field">
          <label htmlFor={id('status')}>{t('portal.list.status')}</label>
          <select
            id={id('status')}
            name="status"
            value={draft.status}
            aria-invalid={filtersError !== undefined ? 'true' : undefined}
            aria-describedby={filtersError}
            onChange={(event) => set({ status: toStatus(event.target.value) })}
          >
            {STATUS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {t(option.textKey)}
              </option>
            ))}
          </select>
        </div>
        {filtersError !== undefined && (
          <p id={filtersError} className="portal-error portal-filter-error">
            {errorText}
          </p>
        )}
      </div>

      <div className="portal-filter-actions">
        <button type="submit" className="portal-button">
          {t('portal.list.filters.search')}
        </button>
        <button type="button" className="portal-button portal-button--quiet" onClick={onClear}>
          {t('portal.list.filters.clear')}
        </button>
      </div>
    </form>
  );
}

function toStatus(value: string): TicketFilters['status'] {
  const option = STATUS_OPTIONS.find((candidate) => candidate.value === value);
  return option === undefined ? '' : option.value;
}
