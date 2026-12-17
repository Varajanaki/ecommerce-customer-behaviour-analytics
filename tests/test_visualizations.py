import unittest

import analytics as an
from tests.helpers import sample_frame

try:
    import plotly  # noqa: F401
    HAVE_PLOTLY = True
except ImportError:
    HAVE_PLOTLY = False


@unittest.skipUnless(HAVE_PLOTLY, "plotly not installed")
class VizTests(unittest.TestCase):
    def test_every_figure_builds(self):
        import visualizations as v
        d = an.prepare(sample_frame())
        ct = an.customer_table(d)
        figs = [v.top_products_bar(an.top_products(d)), v.monthly_revenue_line(an.monthly_revenue(d)),
                v.daily_sales_line(an.daily_sales(d)), v.country_bar(an.country_revenue(d)),
                v.status_donut(an.status_distribution(d)), v.quantity_hist(d), v.customer_scatter(ct),
                v.correlation_heatmap(an.correlation_matrix(d)), v.pareto_chart(an.revenue_concentration(d)),
                v.orders_per_customer_hist(ct), v.weekday_hour_heatmap(an.weekday_hour_orders(d)),
                v.weekday_bar(an.weekday_orders(d)), v.return_bar(an.return_analysis(d)["by_product"]),
                v.monthly_growth_bar(an.monthly_revenue(d)), v.empty_figure()]
        self.assertTrue(all(f is not None for f in figs))


if __name__ == "__main__":
    unittest.main()
