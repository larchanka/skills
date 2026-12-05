# Tables

Use tables for precise comparisons, inventories, logs, and datasets where readers need to inspect individual values.

## Basic table

```html
<div class="table-wrap">
  <table>
    <thead>
      <tr>
        <th scope="col">Service</th>
        <th scope="col">Owner</th>
        <th scope="col">Status</th>
        <th scope="col">Updated</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Accounts API</td>
        <td>Identity</td>
        <td><span class="badge badge-success">Healthy</span></td>
        <td>2 min ago</td>
      </tr>
    </tbody>
  </table>
</div>
```

## Sortable table heading

```html
<th scope="col">
  <button type="button" class="table-sort" data-sort="name">
    Service ↕
  </button>
</th>
```

Only add sort controls when the page includes working sorting behavior. The `data-sort` attribute is a hook for the example data explorer script; it is not automatically functional on its own.

## Table rules

- Use `<thead>` and `<tbody>`.
- Use `<th scope="col">` for column headings.
- Keep column names concise.
- Align numeric values consistently.
- Include units in headings or values.
- Use `.table-wrap` around wide tables so they can scroll horizontally on narrow screens.
- Do not replace a table with a chart when exact values matter.
- For very large datasets, show a useful subset or provide pagination/filtering rather than rendering thousands of rows at once.
