<script lang="ts">
  import { _ } from 'svelte-i18n';

  import { States } from '@mathesar/api/rest/utils/requestUtils';
  import { MiniPagination } from '@mathesar/components/mini-pagination';
  import RefreshButton from '@mathesar/components/RefreshButton.svelte';
  import { iconAddNew } from '@mathesar/icons';
  import { getTabularDataStoreFromContext } from '@mathesar/stores/table-data';
  import { getFirstEditableColumn } from '@mathesar/stores/table-data/processedColumns';
  import Pagination, {
    allRowsLimit,
    tablePageSizes as pageSizeOptions,
  } from '@mathesar/utils/Pagination';
  import { Select, SpinnerButton } from '@mathesar-component-library';

  import SpreadsheetSummary from './actions-pane/SpreadsheetSummary.svelte';

  const tabularData = getTabularDataStoreFromContext();
  const numberFormatter = new Intl.NumberFormat();
  const breakpoints = {
    miniPaginationDropdownIndicator: 430,
    newAndUnsavedRecordCounts: 450,
    paginationTotalPages: 510,
    pageSizeDropdown: 590,
    newRecordLabel: 690,
    refreshLabel: 720,
    leftAndRightBounds: 770,
  };

  export let context: 'page' | 'widget' = 'page';

  let width: number;

  $: ({
    recordsData,
    meta,
    isLoading,
    columnsDataStore,
    constraintsDataStore,
    canInsertRecords,
    processedColumns,
    selection,
  } = $tabularData);
  $: ({ pagination } = meta);
  $: ({ leftBound } = $pagination);
  $: ({
    totalCount,
    state,
    newRecords,
    persistedNewRecords,
    fetchedRecordRows,
    nextBatch,
  } = recordsData);
  $: batchError = recordsData.error;
  $: recordState = $state;
  $: columnsFetchStatus = columnsDataStore.fetchStatus;
  $: max = Math.min(
    $totalCount ?? 0,
    leftBound + $fetchedRecordRows.length - 1,
  );
  $: isError =
    $columnsFetchStatus?.state === 'failure' ||
    recordState === States.Error ||
    $constraintsDataStore.state === States.Error;
  $: hasNewRecordButton = context !== 'widget' && $canInsertRecords;
  $: refreshButtonState = (() => {
    let buttonState: 'loading' | 'error' | undefined = undefined;
    if ($isLoading) {
      buttonState = 'loading';
    }
    if (isError) {
      buttonState = 'error';
    }
    return buttonState;
  })();

  let refreshVersion = 0;
  $: rowBudget = Math.min(
    allRowsLimit,
    Math.floor(100000 / Math.max(1, $processedColumns.size)),
  );
  $: canShowAll =
    $totalCount !== undefined && $totalCount > 0 && $totalCount <= rowBudget;
  $: if (
    $pagination.size === allRowsLimit &&
    $totalCount !== undefined &&
    $totalCount > rowBudget
  ) {
    $pagination = new Pagination({ page: 1, size: 500 });
  }
  function refresh() {
    refreshVersion += 1;
    void $tabularData.refresh();
  }

  async function addRecord() {
    await $tabularData.addNewRecord();

    // Select and focus the first editable cell in the new record row so that
    // the user can start editing immediately.
    selection.update((s) =>
      s.ofNewRecordDataEntryCell(
        getFirstEditableColumn($processedColumns.values())?.id.toString(),
      ),
    );
  }
</script>

<div
  class="status-pane"
  class:context-widget={context === 'widget'}
  class:context-page={context === 'page'}
  bind:clientWidth={width}
>
  <div class="status-pane-items-section">
    {#if hasNewRecordButton}
      <SpinnerButton
        disabled={$isLoading}
        size="medium"
        appearance="primary"
        onClick={addRecord}
        icon={iconAddNew}
        label={width > breakpoints.newRecordLabel
          ? $_('new_record')
          : undefined}
      />
    {/if}
    <div class="record-count">
      {#if $totalCount}
        <span>
          {#if width > breakpoints.leftAndRightBounds}
            {$_('showing_n_to_m_of_total', {
              values: {
                leftBound: numberFormatter.format(leftBound),
                rightBound: numberFormatter.format(max),
                totalCount: numberFormatter.format($totalCount),
              },
            })}
          {:else}
            {$_('count_records', {
              values: { count: numberFormatter.format($totalCount) },
            })}
          {/if}
        </span>
      {:else if recordState !== States.Loading}
        {$_('no_records_found')}
      {/if}

      {#if width > breakpoints.newAndUnsavedRecordCounts}
        {#if $persistedNewRecords.length > 0}
          <span class="pill">
            +{$_('count_new_records', {
              values: {
                count: $persistedNewRecords.length,
              },
            })}
          </span>
        {/if}

        {#if $newRecords.length - $persistedNewRecords.length > 0}
          <span class="pill">
            +{$_('count_unsaved_records', {
              values: {
                count: $newRecords.length - $persistedNewRecords.length,
              },
            })}
          </span>
        {/if}
      {/if}
    </div>
  </div>

  {#if context === 'page'}<SpreadsheetSummary
      footer
      totalCount={$totalCount}
      {refreshVersion}
    />{/if}
  <div class="status-pane-items-section">
    {#if $totalCount !== undefined}
      {#if context === 'page' && $pagination.size !== allRowsLimit}
        <button
          class="all-rows"
          disabled={!canShowAll}
          title={`Show all matching rows in this grid (up to ${rowBudget.toLocaleString()} rows at this width). Filter a larger result first.`}
          on:click={() => {
            $pagination = new Pagination({ page: 1, size: allRowsLimit });
          }}>{$_('show_all_rows')}</button
        >
      {/if}
      {#if context === 'page' && $nextBatch === 'error'}
        <button
          type="button"
          title={$batchError}
          on:click={() => recordsData.loadNextBatch()}
          >{$_('retry_loading_rows')}</button
        >
      {:else if context === 'page' && $nextBatch === 'loading'}
        <span role="status">{$_('loading_more_rows')}</span>
      {/if}
      <MiniPagination
        bind:pagination={$pagination}
        recordCount={$totalCount ?? 0}
        pageSizeOptions={width <= breakpoints.pageSizeDropdown
          ? pageSizeOptions
          : undefined}
        showTotalPages={width > breakpoints.paginationTotalPages}
        hasDropdownIndicator={width >
          breakpoints.miniPaginationDropdownIndicator}
      />
      {#if width > breakpoints.pageSizeDropdown}
        <div class="page-size-dropdown">
          <Select
            triggerAppearance="secondary"
            options={$pagination.size === allRowsLimit
              ? [...pageSizeOptions, allRowsLimit]
              : pageSizeOptions}
            getLabel={(n) =>
              n === allRowsLimit ? 'All rows' : String(n ?? '')}
            value={$pagination.size}
            on:change={(e) => {
              $pagination = new Pagination({
                page: 1,
                size: e.detail,
              });
            }}
          />
        </div>
      {/if}
    {/if}
    <RefreshButton
      on:click={refresh}
      state={refreshButtonState}
      showLabel={width > breakpoints.refreshLabel}
    />
  </div>
</div>

<style lang="scss">
  .all-rows {
    white-space: nowrap;
    color: inherit;
    background: var(--color-bg-control);
    border: 1px solid var(--color-border-control);
    border-radius: 4px;
    padding: 0.25rem 0.45rem;
    cursor: pointer;
  }
  .all-rows:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .status-pane {
    gap: 0.7rem;
    flex-wrap: wrap;
    padding: var(--status-bar-padding);
    display: flex;
    align-items: center;
    justify-content: space-between;
    position: relative;
    flex-shrink: 0;
    flex-basis: 32px;

    &.context-widget {
      font-size: 80%;
    }

    .record-count {
      display: inline-flex;
      align-items: center;
      gap: var(--sm5);
    }

    .pill {
      font-size: var(--sm2);
      display: inline-block;
      border: 1px solid var(--color-border-control);
      border-radius: var(--border-radius-m);
      padding: var(--sm6);
    }
    .page-size-dropdown {
      width: min-content;
      & > :global(*) {
        background: var(--color-bg-control);
        border-color: var(--color-border-control);
      }
    }
  }

  .status-pane-items-section {
    display: flex;
    flex-direction: row;
    align-items: center;

    > :global(* + *) {
      margin-left: 1rem;
    }
  }
</style>
