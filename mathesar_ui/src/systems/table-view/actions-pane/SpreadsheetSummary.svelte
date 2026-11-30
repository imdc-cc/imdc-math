<script lang="ts">
  import { _ } from 'svelte-i18n';

  import { api } from '@mathesar/api/rpc';
  import { getTabularDataStoreFromContext } from '@mathesar/stores/table-data';
  import { getErrorMessage } from '@mathesar/utils/errors';
  import { Button, Dropdown } from '@mathesar-component-library';

  const tabularData = getTabularDataStoreFromContext();
  let open = false;
  let offsets = [0];
  const operations = { count: 'COUNT(*)', sum: 'SUM', avg: 'AVG' };

  function previousPage() {
    offsets = offsets.slice(0, -1);
  }

  function nextPage(next: number | null) {
    if (next !== null) offsets = [...offsets, next];
  }
  $: ({ table, processedColumns, meta } = $tabularData);
  $: ({ filtering, grouping, summaryMeasure } = meta);
  $: numericColumns = [...$processedColumns.values()].filter(
    (c) =>
      c.currentRolePrivileges.has('SELECT') &&
      c.abstractType.cellInfo.type === 'number',
  );
  $: params = {
    database_id: table.schema.database.id,
    table_oid: table.oid,
    ...$filtering.recordsRequestParams(),
    ...$grouping.recordsRequestParams(),
    measure: $summaryMeasure,
  };
  // A changed filter or grouping starts a fresh list of result groups.
  $: params, (offsets = [0]);
  $: offset = offsets[offsets.length - 1];
  $: result = open
    ? api.records.summarize({ ...params, offset }).run()
    : undefined;

  function refreshSummary() {
    result = api.records.summarize({ ...params, offset }).run();
  }
</script>

<Dropdown bind:isOpen={open} triggerAppearance="secondary" autoReposition>
  <span slot="trigger">{$_('spreadsheet_summary')}</span>
  <div slot="content" class="summary">
    <label>
      {$_('measure_column')}
      <select aria-label={$_('measure_column')} bind:value={$summaryMeasure}>
        <option value={undefined}>{$_('count_rows_only')}</option>
        {#each numericColumns as pc (pc.id)}
          <option value={pc.column.id}>{pc.column.name}</option>
        {/each}
      </select>
    </label>
    {#if result}
      {#await result}
        <span>{$_('loading')}</span>
      {:then response}
        <table>
          <thead
            ><tr>
              {#each $grouping.entries as entry}
                <th
                  >{$processedColumns.get(entry.columnId)?.column.name ??
                    entry.columnId}</th
                >
              {/each}
              <th>{operations.count}</th>
              {#if $summaryMeasure !== undefined}<th>{operations.sum}</th><th
                  >{operations.avg}</th
                >{/if}
            </tr></thead
          >
          <tbody>
            {#each response.groups as group}
              <tr>
                {#each group.keys as key}<td>{key ?? 'NULL'}</td>{/each}
                <td>{group.count}</td>
                {#if $summaryMeasure !== undefined}<td>{group.sum ?? '—'}</td
                  ><td>{group.avg ?? '—'}</td>{/if}
              </tr>
            {/each}
          </tbody>
        </table>
        {#if !response.groups.length}<span>{$_('no_records_found')}</span>{/if}
        <div class="controls">
          {#if offset}<Button on:click={previousPage}
              >{$_('previous_groups')}</Button
            >{/if}
          {#if response.next_offset !== null}
            <Button on:click={() => nextPage(response.next_offset)}
              >{$_('next_groups')}</Button
            >
          {/if}
        </div>
      {:catch e}
        <span role="alert">{getErrorMessage(e)}</span>
      {/await}
      <Button on:click={refreshSummary}>{$_('refresh')}</Button>
    {/if}
  </div>
</Dropdown>

<style>
  .summary {
    display: grid;
    gap: 0.6rem;
    padding: 0.75rem;
    max-height: 65vh;
    max-width: 80vw;
    overflow: auto;
  }
  table {
    border-collapse: collapse;
    font-variant-numeric: tabular-nums;
  }
  th,
  td {
    padding: 0.3rem 0.6rem;
    text-align: end;
    border-bottom: 1px solid var(--color-border-grid);
  }
  .controls {
    display: flex;
    gap: 0.5rem;
  }
</style>
