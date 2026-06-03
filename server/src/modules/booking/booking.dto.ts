import { IsString, IsInt, IsOptional } from 'class-validator';

export class CreateBookingDto {
  @IsInt()
  courtId: number;

  @IsString()
  bookingDate: string;

  @IsString()
  startTime: string;

  @IsString()
  endTime: string;

  @IsString()
  @IsOptional()
  remark?: string;
}

export class QueryAvailableDto {
  @IsInt()
  venueId: number;

  @IsString()
  date: string;

  @IsString()
  @IsOptional()
  courtType?: string;
}
