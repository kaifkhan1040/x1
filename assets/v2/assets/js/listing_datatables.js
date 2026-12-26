/**
 * DataTables Basic
 */

'use strict';

let fv, offCanvasEl;
document.addEventListener('DOMContentLoaded', function (e) {
  (function () {
   

    // FlatPickr Initialization & Validation
    const flatpickrDate = document.querySelector('[name="basicDate"]');

    if (flatpickrDate) {
      flatpickrDate.flatpickr({
        enableTime: false,
        monthSelectorType: 'static',
        static: true,
        // See https://flatpickr.js.org/formatting/
        dateFormat: 'm/d/Y',
        // After selecting a date, we need to revalidate the field
        onChange: function () {
          fv.revalidateField('basicDate');
        }
      });
    }
  })();

  // init function
  const dt_basic_table = document.querySelector('.datatables-basic');
  let dt_basic;

  if (dt_basic_table) {
    const currencySymbol = dt_basic_table.dataset.currencySymbol || '';
    const renderCurrency = function (data, type) {
      if (type !== 'display') return data;
      if (data === null || data === undefined || data === '') return `${currencySymbol}0.00`;
      const amount = Number(data);
      return Number.isFinite(amount) ? `${currencySymbol}${amount.toFixed(2)}` : data;
    };
    const formatExportAmount = function (value, columnIndex) {
      if (![5, 6, 7, 9].includes(columnIndex)) return null;
      let text = value && typeof value === 'object'
        ? (value.textContent || value.innerText || '')
        : String(value ?? '');
      if (text.includes('<')) {
        const parser = new DOMParser();
        text = parser.parseFromString(text, 'text/html').body.textContent || '';
      }
      text = text.trim();
      if (!text) return `${currencySymbol}0.00`;
      const amount = Number(text.replace(/[£$€,\s]/g, ''));
      return Number.isFinite(amount) ? `${currencySymbol}${amount.toFixed(2)}` : `${currencySymbol}0.00`;
    };

    // Register the bundled virtual file system before PDF export is used.
    if (window.pdfMake && window.pdfFonts && !window.pdfMake.vfs) {
      window.pdfMake.vfs = window.pdfFonts.pdfMake?.vfs || window.pdfFonts.vfs || window.pdfFonts;
    }

    let selectedMonth = Number(dt_basic_table.dataset.currentMonth);
    let selectedYear = Number(dt_basic_table.dataset.currentYear);
    const getExportDateRange = function () {
      const startDate = new Date(selectedYear, selectedMonth - 1, 1);
      const endDate = new Date(selectedYear, selectedMonth, 0);
      const formatDate = date => new Intl.DateTimeFormat('en-GB', {
        day: '2-digit', month: 'short', year: 'numeric'
      }).format(date);
      return `${formatDate(startDate)} to ${formatDate(endDate)}`;
    };
    const getExportFilename = () => `Listings Overview - ${getExportDateRange()}`;
    const filterHost = document.createElement('div');
    filterHost.className = 'listing-filter-host';
    dt_basic = new DataTable(dt_basic_table, {
      drawCallback: function () {
        if (!window.bootstrap?.Tooltip) return;
        this.api().rows({ page: 'current' }).nodes().toArray().forEach(row => {
          row.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(element => {
            window.bootstrap.Tooltip.getOrCreateInstance(element);
          });
        });
      },
      pageLength: 20,
      lengthChange: false,
      ajax: {
                    url: '/landlord/listing_list',
                    dataSrc: 'data',
                    data: function (request) {
                      request.month = selectedMonth;
                      request.year = selectedYear;
                    }
                },
      columns: [
        { data: 'responsive_id', visible: false }, // 1
          // { data: null, defaultContent: '', orderable: false }, // 2 checkbox
          { data: 'sr', visible: false }, // Keep Sr available for exports, hide it in the table.
          { data: 'id' },
          { data: 'postcode' },
          {
            data: 'name',
            render: function (data, type) {
              if (data === null || data === undefined) return data;
              const name = String(data);
              if (type !== 'display') return name;
              const characters = Array.from(name);
              if (characters.length <= 20) return name;
              const label = `${characters.slice(0, 20).join('')}..`;
              const safeName = name.replace(/&/g, '&amp;').replace(/\"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
              return `<span data-bs-toggle="tooltip" data-bs-placement="top" data-bs-title="${safeName}">${label}</span>`;
            }
          },
          { data: 'earning', render: renderCurrency },
          { data: 'expenses', render: renderCurrency },
          { data: 'profit', render: renderCurrency },
          { data: 'dues' },
          { data: 'loss', render: renderCurrency },
          { data: 'property_status' },
          // { data: null }
      ],
      columnDefs: [
        { targets: [0, 1, 5, 6, 7, 8, 9, 10], searchable: false },
        { targets: [2, 3, 4], searchable: true },
        {
          targets: [1, 2, 3, 5, 6, 7, 8, 9],
          className: 'text-center'
        },
        {
          targets: 4,
          className: 'text-start'
        },
        {
          targets: 1,
          width: '1.5rem',
          className: 'text-center text-nowrap'
        },
        {
          targets: 2,
          width: '2.75rem',
          className: 'text-center text-nowrap'
        },
        {
          // For Responsive
           className: 'control',
          orderable: false,
          responsivePriority: 2,
          targets: 0
        },
        // {
        //   // For Checkboxes
        //   targets: 1,
        //   orderable: false,
        //   searchable: false,
        //   responsivePriority: 3,
        //   checkboxes: true,
        //   render: function () {
        //     return '<input type="checkbox" class="dt-checkboxes form-check-input">';
        //   },
        //   checkboxes: {
        //     selectAllRender: '<input type="checkbox" class="form-check-input">'
        //   }
        // },
        {
          targets: 1,
          searchable: false,
          visible: true
        },
        {
          targets: 3,
          searchable: true,
          visible: true
        },
        {
          targets: 2,
          searchable: true
        },
        {
          // Avatar image/badge, Name and post
         targets: 2,  // ID column
    render: function (data, type, full, meta) {
      return `<a href="/landlord/listing-dashboard/${data}/" class="text-primary">${data}</a>`;
    }
        },
        {
          responsivePriority: 1,
          targets: 4
        },
        {
          // Label
          targets: -2,
          render: function (data, type, full, meta) {
            if (type === 'display' && data !== null && data !== undefined && data !== '') {
              const amount = Number(data);
              if (Number.isFinite(amount)) return `${currencySymbol}${amount.toFixed(2)}`;
            }

            const statusNumber = full.status;
            const statuses = {
              1: { title: 'Current', class: 'bg-label-primary' },
              2: { title: 'Professional', class: 'bg-label-success' },
              3: { title: 'Rejected', class: 'bg-label-danger' },
              4: { title: 'Resigned', class: 'bg-label-warning' },
              5: { title: 'Applied', class: 'bg-label-info' }
            };

            if (typeof statuses[statusNumber] === 'undefined') return data;

            return `
              <span class="badge ${statuses[statusNumber].class}">
                ${statuses[statusNumber].title}
              </span>
            `;
          }
        },
        {
          targets: -1,
          render: function (data, type) {
            if (type !== 'display') return data;
            const styles = {
              Active: 'bg-label-success',
              Inactive: 'bg-label-secondary',
              Dissolved: 'bg-label-danger'
            };
            return `<span class="badge ${styles[data] || 'bg-label-secondary'}">${data || 'Inactive'}</span>`;
          }
        },
        // {
        //   // Actions
        //   targets: -1,
        //   title: 'Actions',
        //   orderable: false,
        //   searchable: false,
        //   render: function (data, type, full, meta) {
        //     return (
        //       '<div class="d-inline-block">' +
        //       '<a href="javascript:;" class="btn btn-icon btn-text-secondary rounded-pill waves-effect dropdown-toggle hide-arrow" data-bs-toggle="dropdown"><i class="icon-base ti tabler-dots-vertical"></i></a>' +
        //       '<ul class="dropdown-menu dropdown-menu-end m-0">' +
        //       '<li><a href="javascript:;" class="dropdown-item">Details</a></li>' +
        //       '<li><a href="javascript:;" class="dropdown-item">Archive</a></li>' +
        //       '<div class="dropdown-divider"></div>' +
        //       '<li><a href="javascript:;" class="dropdown-item text-danger delete-record">Delete</a></li>' +
        //       '</ul>' +
        //       '</div>' +
        //       '<a href="javascript:;" class="btn btn-icon btn-text-secondary rounded-pill waves-effect item-edit"><i class="icon-base ti tabler-pencil"></i></a>'
        //     );
        //   }
        // }
      ],
      select: {
        style: 'multi',
        selector: 'td:nth-child(2)'
      },
      order: [[1, 'asc']],
      layout: {
        top2Start: {
          rowClass: 'row card-header flex-column flex-md-row border-bottom mx-0 px-3',
          features: [filterHost]
        },
        top2End: {
          features: [
            {
              buttons: [
                {
                  extend: 'collection',
                  className: 'btn btn-label-primary dropdown-toggle me-4',
                  text: '<span class="d-flex align-items-center gap-2"><i class="icon-base ti tabler-upload icon-xs me-sm-1"></i> <span class="d-none d-sm-inline-block">Export</span></span>',
                  buttons: [
                    {
                      extend: 'print',
                      text: `<span class="d-flex align-items-center"><i class="icon-base ti tabler-printer me-1"></i>Print</span>`,
                      className: 'dropdown-item',
                      title: getExportFilename,
                      exportOptions: {
        columns: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                        orthogonal: 'export',
                        format: {
                          body: function (inner, coldex, rowdex) {
                              if (coldex === 4) return dt_basic.cell(rowdex, coldex).data() ?? inner;
                              const amount = formatExportAmount(inner, rowdex);
                              if (amount !== null) return amount;
                            // DataTables may pass a DOM node instead of an HTML string.
                            const value = inner && typeof inner === 'object'
                              ? (inner.outerHTML || inner.textContent || '')
                              : String(inner ?? '');
                            if (value.length <= 0) return value;

                            // Check if inner is HTML content
                            if (value.indexOf('<') > -1) {
                              const parser = new DOMParser();
                              const doc = parser.parseFromString(value, 'text/html');

                              // Get all text content
                              let text = '';

                              // Handle specific elements
                              const userNameElements = doc.querySelectorAll('.user-name');
                              if (userNameElements.length > 0) {
                                userNameElements.forEach(el => {
                                  // Get text from nested structure
                                  const nameText =
                                    el.querySelector('.fw-medium')?.textContent ||
                                    el.querySelector('.d-block')?.textContent ||
                                    el.textContent;
                                  text += nameText.trim() + ' ';
                                });
                              } else {
                                // Get regular text content
                                text = doc.body.textContent || doc.body.innerText;
                              }

                              return text.trim();
                            }

                            return value;
                          }
                        }
                      },
                      customize: function (win) {
                        win.document.body.style.color = config.colors.headingColor;
                        win.document.body.style.borderColor = config.colors.borderColor;
                        win.document.body.style.backgroundColor = config.colors.bodyBg;
                        const table = win.document.body.querySelector('table');
                        table.classList.add('compact');
                        table.style.color = 'inherit';
                        table.style.borderColor = 'inherit';
                        table.style.backgroundColor = 'inherit';
                      }
                    },
                    {
                      extend: 'csv',
                      text: `<span class="d-flex align-items-center"><i class="icon-base ti tabler-file-text me-1"></i>Csv</span>`,
                      className: 'dropdown-item',
                      filename: getExportFilename,
                      bom: true,
                      exportOptions: {
                        columns: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                        orthogonal: 'export',
                        format: {
                          body: function (inner, coldex, rowdex) {
                            if (coldex === 4) return dt_basic.cell(rowdex, coldex).data() ?? inner;
                            const amount = formatExportAmount(inner, rowdex);
                            if (amount !== null) return amount;
                            if (inner.length <= 0) return inner;

                            // Parse HTML content
                            const parser = new DOMParser();
                            const doc = parser.parseFromString(inner, 'text/html');

                            let text = '';

                            // Handle user-name elements specifically
                            const userNameElements = doc.querySelectorAll('.user-name');
                            if (userNameElements.length > 0) {
                              userNameElements.forEach(el => {
                                // Get text from nested structure - try different selectors
                                const nameText =
                                  el.querySelector('.fw-medium')?.textContent ||
                                  el.querySelector('.d-block')?.textContent ||
                                  el.textContent;
                                text += nameText.trim() + ' ';
                              });
                            } else {
                              // Handle other elements (status, role, etc)
                              text = doc.body.textContent || doc.body.innerText;
                            }

                            return text.trim();
                          }
                        }
                      }
                    },
                    
                    {
                      extend: 'pdf',
                      text: `<span class="d-flex align-items-center"><i class="icon-base ti tabler-file-description me-1"></i>Pdf</span>`,
                      className: 'dropdown-item',
                      filename: getExportFilename,
                      title: getExportFilename,
                      exportOptions: {
                        columns: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                        orthogonal: 'export',
                        format: {
                          body: function (inner, coldex, rowdex) {
                            if (coldex === 4) return dt_basic.cell(rowdex, coldex).data() ?? inner;
                            const amount = formatExportAmount(inner, rowdex);
                            if (amount !== null) return amount;
                            if (inner.length <= 0) return inner;

                            // Parse HTML content
                            const parser = new DOMParser();
                            const doc = parser.parseFromString(inner, 'text/html');

                            let text = '';

                            // Handle user-name elements specifically
                            const userNameElements = doc.querySelectorAll('.user-name');
                            if (userNameElements.length > 0) {
                              userNameElements.forEach(el => {
                                // Get text from nested structure - try different selectors
                                const nameText =
                                  el.querySelector('.fw-medium')?.textContent ||
                                  el.querySelector('.d-block')?.textContent ||
                                  el.textContent;
                                text += nameText.trim() + ' ';
                              });
                            } else {
                              // Handle other elements (status, role, etc)
                              text = doc.body.textContent || doc.body.innerText;
                            }

                            return text.trim();
                          }
                        }
                      }
                    },
                    {
                      extend: 'copy',
                      text: `<i class="icon-base ti tabler-copy me-1"></i>Copy`,
                      className: 'dropdown-item',
                      exportOptions: {
                        columns: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                        orthogonal: 'export',
                        format: {
                          body: function (inner, coldex, rowdex) {
                            if (coldex === 4) return dt_basic.cell(rowdex, coldex).data() ?? inner;
                            const amount = formatExportAmount(inner, rowdex);
                            if (amount !== null) return amount;
                            if (inner.length <= 0) return inner;

                            // Parse HTML content
                            const parser = new DOMParser();
                            const doc = parser.parseFromString(inner, 'text/html');

                            let text = '';

                            // Handle user-name elements specifically
                            const userNameElements = doc.querySelectorAll('.user-name');
                            if (userNameElements.length > 0) {
                              userNameElements.forEach(el => {
                                // Get text from nested structure - try different selectors
                                const nameText =
                                  el.querySelector('.fw-medium')?.textContent ||
                                  el.querySelector('.d-block')?.textContent ||
                                  el.textContent;
                                text += nameText.trim() + ' ';
                              });
                            } else {
                              // Handle other elements (status, role, etc)
                              text = doc.body.textContent || doc.body.innerText;
                            }

                            return text.trim();
                          }
                        }
                      }
                    }
                  ]
                },
                {
                  text: '<span class="d-flex align-items-center gap-2"><i class="icon-base ti tabler-plus icon-sm"></i> <span class="d-none d-sm-inline-block">Add Listing</span></span>',
                  className: 'create-new btn btn-primary',
                  action: function (e, dt, node, config) {
                        window.location.href = '/landlord/listing-add';
                    }
                }
              ]
            }
          ]
        },
        topEnd: {
          search: {
            placeholder: 'Search by ID, Post code, or Property name'
          }
        },
        bottomStart: {
          rowClass: 'row mx-3 justify-content-between',
          features: ['info']
        },
        bottomEnd: 'paging'
      },
      language: {
        search: '',
        paginate: {
          next: '<i class="icon-base ti tabler-chevron-right scaleX-n1-rtl icon-18px"></i>',
          previous: '<i class="icon-base ti tabler-chevron-left scaleX-n1-rtl icon-18px"></i>',
          first: '<i class="icon-base ti tabler-chevrons-left scaleX-n1-rtl icon-18px"></i>',
          last: '<i class="icon-base ti tabler-chevrons-right scaleX-n1-rtl icon-18px"></i>'
        }
      },
      responsive: {
        details: {
          display: DataTable.Responsive.display.modal({
            header: function (row) {
              const data = row.data();
              return 'Details of ' + data['full_name'];
            }
          }),
          type: 'column',
          renderer: function (api, rowIdx, columns) {
            const data = columns
              .map(function (col) {
                return col.title !== '' // Do not show row in modal popup if title is blank (for check box)
                  ? `<tr data-dt-row="${col.rowIndex}" data-dt-column="${col.columnIndex}">
                      <td>${col.title}:</td>
                      <td>${col.data}</td>
                    </tr>`
                  : '';
              })
              .join('');

            if (data) {
              const div = document.createElement('div');
              div.classList.add('table-responsive');
              const table = document.createElement('table');
              div.appendChild(table);
              table.classList.add('table');
              table.classList.add('datatables-basic');
              const tbody = document.createElement('tbody');
              tbody.innerHTML = data;
              table.appendChild(tbody);
              return div;
            }
            return false;
          }
        }
      }
    });

    // Add the period controls on the left side of the table header.
    const tableContainer = dt_basic.table().container();
    const toolbarEnd = tableContainer.querySelector('.dt-layout-end');
    const exportButtons = toolbarEnd?.querySelector('.dt-buttons');
    if (toolbarEnd && exportButtons) {
      const propertyViewButton = document.createElement('button');
      propertyViewButton.type = 'button';
      propertyViewButton.className = 'btn btn-sm btn-outline-primary property-view-toolbar-btn me-2';
      propertyViewButton.textContent = 'Set View';
      propertyViewButton.setAttribute('data-bs-toggle', 'modal');
      propertyViewButton.setAttribute('data-bs-target', '#propertyOrderModal');
      toolbarEnd.insertBefore(propertyViewButton, exportButtons);
    }
    const filterCell = tableContainer.querySelector('.listing-filter-host');
    const filterRow = filterCell?.closest('.dt-layout-row');
    const searchElement = tableContainer.querySelector('.dt-search');
    let searchSlot = null;
    if (filterCell && searchElement) {
      const searchRow = searchElement.closest('.dt-layout-row');
      searchSlot = document.createElement('div');
      searchSlot.className = 'listing-search-center';
      searchSlot.appendChild(searchElement);
      if (searchRow && searchRow !== filterRow) searchRow.remove();
    }

    if (filterCell) {
      const monthNames = [
        'January', 'February', 'March', 'April', 'May', 'June',
        'July', 'August', 'September', 'October', 'November', 'December'
      ];
      const years = (dt_basic_table.dataset.filterYears || String(selectedYear))
        .split(',').map(Number).filter(Number.isFinite);
      const filter = document.createElement('div');
      filter.className = 'listing-period-filter d-flex flex-wrap align-items-center gap-2';

      const monthSelect = document.createElement('select');
      monthSelect.className = 'form-select';
      monthSelect.setAttribute('aria-label', 'Filter listings by month');
      const yearSelect = document.createElement('select');
      yearSelect.className = 'form-select';
      yearSelect.setAttribute('aria-label', 'Filter listings by year');

      years.forEach(year => {
        const option = document.createElement('option');
        option.value = year;
        option.textContent = year;
        option.selected = year === selectedYear;
        yearSelect.appendChild(option);
      });

      function populateMonths(year, preferredMonth) {
        monthSelect.innerHTML = '';
        for (let month = 1; month <= 12; month += 1) {
          const option = document.createElement('option');
          option.value = month;
          option.textContent = monthNames[month - 1].slice(0, 3);
          option.selected = month === preferredMonth;
          monthSelect.appendChild(option);
        }
        if (!monthSelect.value) monthSelect.value = '1';
      }

      populateMonths(selectedYear, selectedMonth);
      yearSelect.addEventListener('change', function () {
        const year = Number(yearSelect.value);
        const month = Number(monthSelect.value);
        populateMonths(year, month);
      });

      const showButton = document.createElement('button');
      showButton.type = 'button';
      showButton.className = 'btn btn-primary';
      showButton.textContent = 'Go';
      showButton.addEventListener('click', function () {
        selectedMonth = Number(monthSelect.value);
        selectedYear = Number(yearSelect.value);
        dt_basic.ajax.reload();
      });

      filter.append(monthSelect, yearSelect, showButton);
      filterCell.appendChild(filter);
      if (searchSlot) filterCell.appendChild(searchSlot);
    }

    // Add New record
    // ? Remove/Update this code as per your requirements
  

    //? The 'delete-record' class is necessary for the functionality of the following code.
    document.addEventListener('click', function (e) {
      if (e.target.classList.contains('delete-record')) {
        dt_basic.row(e.target.closest('tr')).remove().draw();
        const modalEl = document.querySelector('.dtr-bs-modal');
        if (modalEl && modalEl.classList.contains('show')) {
          const modal = bootstrap.Modal.getInstance(modalEl);
          modal?.hide();
        }
      }
    });
  }



  // Filter form control to default size
  // ? setTimeout used for multilingual table initialization
  setTimeout(() => {
    const elementsToModify = [
      { selector: '.dt-buttons .btn', classToRemove: 'btn-secondary' },
      { selector: '.dt-search .form-control', classToRemove: 'form-control-sm' },
      { selector: '.dt-length .form-select', classToRemove: 'form-select-sm' },
      { selector: '.dt-layout-table', classToRemove: 'row mt-2' },
      { selector: '.dt-layout-end', classToAdd: 'mt-0' },
      { selector: '.dt-layout-end .dt-search', classToAdd: 'mt-0 mt-md-6 mb-6' },
      { selector: '.dt-layout-start', classToAdd: 'mt-0' },
      { selector: '.dt-layout-end .dt-buttons', classToAdd: 'mb-0' },
      { selector: '.dt-layout-full', classToRemove: 'col-md col-12', classToAdd: 'table-responsive' }
    ];

    // Delete record
    elementsToModify.forEach(({ selector, classToRemove, classToAdd }) => {
      document.querySelectorAll(selector).forEach(element => {
        if (classToRemove) {
          classToRemove.split(' ').forEach(className => element.classList.remove(className));
        }
        if (classToAdd) {
          classToAdd.split(' ').forEach(className => element.classList.add(className));
        }
      });
    });
  }, 100);
});
