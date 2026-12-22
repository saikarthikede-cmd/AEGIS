import { apiRequest } from "./api";

export interface CompanyTerms {
  terms: string[];
  total: number;
  limit: number;
  /** Counts from the last change; never term values. */
  added: number;
  removed: number;
  skipped: number;
  skip_reasons: Record<string, number>;
  approvals_cancelled: number;
}

export function listCompanyTerms(): Promise<CompanyTerms> {
  return apiRequest<CompanyTerms>("/company-terms");
}

export function addCompanyTerms(terms: string[]): Promise<CompanyTerms> {
  return apiRequest<CompanyTerms>("/company-terms", {
    method: "POST",
    body: JSON.stringify({ terms }),
  });
}

export function removeCompanyTerms(terms: string[]): Promise<CompanyTerms> {
  return apiRequest<CompanyTerms>("/company-terms/remove", {
    method: "POST",
    body: JSON.stringify({ terms }),
  });
}

export function importCompanyTerms(text: string): Promise<CompanyTerms> {
  return apiRequest<CompanyTerms>("/company-terms/import", {
    method: "POST",
    body: JSON.stringify({ text }),
  });
}
