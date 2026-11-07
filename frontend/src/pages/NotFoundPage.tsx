import { Link } from 'react-router-dom'
import { PageHeading } from '../components/layout/PageHeading'

export function NotFoundPage() {
  return (
    <>
      <PageHeading documentTitle="Página não encontrada">Página não encontrada</PageHeading>
      <p>
        O endereço acessado não existe. <Link to="/">Voltar à página inicial</Link>
      </p>
    </>
  )
}
