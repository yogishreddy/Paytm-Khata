'use strict';
const { PGlite } = require('@electric-sql/pglite');
const path = require('path');
const database = new PGlite(['test','memory'].includes(process.env.BOLI_LOCAL) ? 'memory://' : path.join(__dirname, '../.local-shop'));

// Use the same migrations and SQL as PostgreSQL. PGlite serializes transactions.
function client(pg) {
  return {
    async query(sql, params) {
      if (!params && sql.includes(';')) return pg.exec(sql);
      const result = await pg.query(sql, params);
      return { rows: result.rows, rowCount: result.rows.length || result.affectedRows };
    }
  };
}
module.exports = {
  ...client(database),
  transaction: fn => database.transaction(tx => fn(client(tx))),
  end: () => database.close()
};
