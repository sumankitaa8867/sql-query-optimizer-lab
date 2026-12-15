import { Component, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.css'
})
export class App {
  private http = inject(HttpClient);
  // Change this to your deployed backend URL when hosting globally
  private apiUrl = 'http://localhost:8000/optimize-sql';

  sqlQuery = `SELECT u.user_id, u.email,
  (SELECT COUNT(*) FROM orders o WHERE o.user_id = u.user_id AND o.total_amount > 1000) AS high_value_orders
FROM users u
WHERE u.tier = 'ENTERPRISE'`;

  loading = false;
  errorMsg = '';
  result: any = null;

  presets = [
    {
      label: 'Correlated Subquery Trap',
      sql: `SELECT u.user_id, u.email,\n  (SELECT COUNT(*) FROM orders o WHERE o.user_id = u.user_id AND o.total_amount > 1000) AS high_value_orders\nFROM users u\nWHERE u.tier = 'ENTERPRISE'`
    },
    {
      label: 'Unindexed 4-Table Join',
      sql: `SELECT u.country, p.category, COUNT(o.order_id) AS total_orders, SUM(oi.quantity * oi.unit_price) AS revenue\nFROM users u\nJOIN orders o ON u.user_id = o.user_id\nJOIN order_items oi ON o.order_id = oi.order_id\nJOIN products p ON oi.product_id = p.product_id\nWHERE u.country = 'India' AND o.status = 'COMPLETED' AND p.category = 'Electronics'\nGROUP BY u.country, p.category`
    },
    {
      label: 'Non-SARGable Date + Sort',
      sql: `SELECT order_id, user_id, total_amount, order_date\nFROM orders\nWHERE EXTRACT(YEAR FROM order_date) = 2026 AND status = 'PENDING'\nORDER BY total_amount DESC\nLIMIT 50`
    }
  ];

  loadPreset(sql: string) {
    this.sqlQuery = sql;
    this.result = null;
    this.errorMsg = '';
  }

  optimizeQuery() {
    if (!this.sqlQuery.trim()) return;
    this.loading = true;
    this.errorMsg = '';
    this.result = null;

    this.http.post(this.apiUrl, { query: this.sqlQuery }).subscribe({
      next: (res) => {
        this.result = res;
        this.loading = false;
      },
      error: (err) => {
        this.errorMsg = err.error?.detail || 'Failed to connect to optimization engine.';
        this.loading = false;
      }
    });
  }
}
