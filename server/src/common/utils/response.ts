// 统一 API 响应格式

export interface ApiResponse<T = any> {
  code: number;
  message: string;
  data: T | null;
}

export function success<T>(data: T, message: string = '操作成功'): ApiResponse<T> {
  return {
    code: 0,
    message,
    data,
  };
}

export function fail(message: string = '操作失败', code: number = -1): ApiResponse<null> {
  return {
    code,
    message,
    data: null,
  };
}

// 分页参数
export interface PageParams {
  page: number;
  pageSize: number;
}

// 分页结果
export interface PageResult<T> {
  list: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export function pageResult<T>(list: T[], total: number, page: number, pageSize: number): PageResult<T> {
  return {
    list,
    total,
    page,
    pageSize,
    totalPages: Math.ceil(total / pageSize),
  };
}
