import { BrowserRouter, Link, Route, Routes, useParams } from 'react-router-dom';
import { Layout } from './components/layout/Layout';
import { EmptyState } from './components/ui/Common';
import { ThemeProvider } from './context/ThemeContext';
import { Overview } from './pages/Overview/Overview';
import { Sources, SourceInformation } from './pages/Sources/Sources';
import { AddSource } from './pages/AddSource/AddSource';
import { Products } from './pages/Products/Products';
import { ProductDetails } from './pages/ProductDetails/ProductDetails';
import { Analytics } from './pages/Analytics/Analytics';
import { History } from './pages/History/History';
import { Settings } from './pages/Settings/Settings';
import { Monitor } from './pages/Monitor/Monitor';
import { Search } from './pages/Search/Search';

function SourceDetails() {
    const { id = '' } = useParams();
    return <SourceInformation key={id} id={id} />;
}

export function App() {
    return (
        <ThemeProvider>
            <BrowserRouter>
                <Routes>
                    <Route element={<Layout />}>
                        <Route index element={<Overview />} />
                        <Route path="sources" element={<Sources />} />
                        <Route path="sources/new" element={<AddSource />} />
                        <Route path="sources/:id" element={<SourceDetails />} />
                        <Route path="sources/:id/edit" element={<AddSource />} />
                        <Route path="products" element={<Products />} />
                        <Route path="products/:id" element={<ProductDetails />} />
                        <Route path="analytics" element={<Analytics />} />
                        <Route path="monitoring" element={<Monitor />} />
                        <Route path="search" element={<Search />} />
                        <Route path="history" element={<History />} />
                        <Route path="history/:id" element={<History />} />
                        <Route path="settings" element={<Settings />} />
                        <Route
                            path="*"
                            element={
                                <EmptyState title="Страница не найдена">
                                    <Link to="/">Вернуться к обзору</Link>
                                </EmptyState>
                            }
                        />
                    </Route>
                </Routes>
            </BrowserRouter>
        </ThemeProvider>
    );
}
