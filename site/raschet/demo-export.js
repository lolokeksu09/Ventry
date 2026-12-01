// Export helpers; financial values are supplied by the existing ledger.
export function download(name,data,type){const url=URL.createObjectURL(new Blob([data],{type})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}

export function historyCsv(book, entries, filtered = false) {
  const cell = value => {
    const text = String(value);
    const escaped = /^[=+\-@\t\r]/.test(text) ? "'" + text : text;
    return '"' + escaped.replace(/"/g, '""') + '"';
  };
  const clients = new Map(book.clients.map(client => [client.id, client]));
  const cancelled = new Set(book.entries.filter(entry => entry.type === 'reversal').map(entry => entry.reverses));
  const columns = ['Клиент', 'Телефон', 'Дата', 'Тип', 'Сумма, ₽', 'Вернуть до', 'Комментарий', 'ID операции', 'Отменяет ID'];
  if (filtered) columns.push('Статус');
  const rows = entries.map(entry => {
    const client = clients.get(entry.clientId);
    const kind = { debt: 'Долг', payment: 'Оплата', reversal: 'Отмена' }[entry.type];
    const row = [client.name, client.phone, entry.date, kind, (entry.amount / 100).toFixed(2).replace('.', ','), entry.due, entry.note, entry.id, entry.reverses || ''];
    if (filtered) row.push(cancelled.has(entry.id) ? 'Отменено' : '');
    return row;
  });
  const csv = '\ufeff' + [columns, ...rows].map(row => row.map(cell).join(';')).join('\r\n');
  return csv;
}
