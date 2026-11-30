<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import { _ } from 'svelte-i18n';

  import { api } from '@mathesar/api/rpc';
  import type { SavedView } from '@mathesar/api/rpc/tables';
  import { getTabularDataStoreFromContext } from '@mathesar/stores/table-data';
  import { getErrorMessage } from '@mathesar/utils/errors';
  import { Button, Dropdown } from '@mathesar-component-library';

  const dispatch = createEventDispatcher<{ recall: string }>();
  const tabularData = getTabularDataStoreFromContext();
  let name = '';
  let open = false;
  let pending = false;
  let error = '';
  $: ({ table, meta } = $tabularData);
  $: serialization = meta.serialization;
  $: scope = { database_id: table.schema.database.id, table_oid: table.oid };
  $: views = open ? api.tables.views.list(scope).run() : undefined;

  async function changeView(action: 'save' | 'delete', viewName: string) {
    pending = true;
    error = '';
    try {
      const params = { ...scope, name: viewName.trim() };
      if (action === 'save') {
        await api.tables.views.save({ ...params, state: $serialization }).run();
        name = '';
      } else {
        await api.tables.views.delete(params).run();
      }
      if (open) views = api.tables.views.list(scope).run();
    } catch (e) {
      error = getErrorMessage(e);
    } finally {
      pending = false;
    }
  }

  function recall(view: SavedView) {
    open = false;
    dispatch('recall', view.state);
  }
</script>

<Dropdown bind:isOpen={open} triggerAppearance="secondary">
  <span slot="trigger">{$_('private_views')}</span>
  <div slot="content" class="views">
    {#if views}
      {#await views}
        <span>{$_('loading')}</span>
      {:then saved}
        <form on:submit|preventDefault={() => changeView('save', name)}>
          <label
            >{$_('view_name')}
            <input bind:value={name} maxlength="128" /></label
          >
          <Button type="submit" disabled={pending || !name.trim()}>
            {saved.some((v) => v.name === name.trim())
              ? $_('replace_view')
              : $_('save')}
          </Button>
        </form>
        {#each saved as view (view.name)}
          <div class="item">
            <Button disabled={pending} on:click={() => recall(view)}
              >{view.name}</Button
            >
            <Button
              disabled={pending}
              on:click={() => changeView('delete', view.name)}
              >{$_('delete_view')}</Button
            >
          </div>
        {/each}
      {:catch e}
        <span role="alert">{getErrorMessage(e)}</span>
      {/await}
    {/if}
    {#if error}<span role="alert">{error}</span>{/if}
  </div>
</Dropdown>

<style>
  .views {
    padding: 0.75rem;
    display: grid;
    gap: 0.5rem;
    max-height: 65vh;
    overflow: auto;
  }
  form,
  .item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
  }
</style>
